import {text} from '../locale';
import { useState, type FormEvent } from "react";
import { ArrowRight, Check, Plus, ShieldCheck } from "lucide-react";
import { api, send, sendVersioned, label, type Row } from "../api";
import { Badge, ErrorMessage, Field } from "../components";
import { formatTime, localValue, zonedISO } from "./fieldTime";
import {requestError} from './requestText';
const weekdays = [
  "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar",
];
export default function Configuration({
  kind,
  record = {},
  data,
  onSave,
}: {
  kind: string;
  record?: Row;
  data: Row;
  onSave: (message: string, result?: Row) => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [selectedSkill, setSelectedSkill] = useState(
      String(record.skills?.[0]?.skill_id || data.skills?.[0]?.id || ""),
    );
  const [selectedSite, setSelectedSite] = useState(
    String(data.sites?.[0]?.id || ""),
  );
  const [hours, setHours] = useState<Row>(
    record.work_hours ||
      Object.fromEntries(
        [0, 1, 2, 3, 4].map((day) => [String(day), ["08:00", "17:00"]]),
      ),
  );
  const [holidayApprovals, setHolidayApprovals] = useState((record.holiday_work_dates || []).join('\n'));
  const matrix = data.matrices?.[0];
  const [edges, setEdges] = useState<
    { from: string; to: string; minutes: number }[]
  >(
    matrix
      ? Object.entries(matrix.minutes).flatMap(([from, destinations]) =>
          Object.entries(destinations as Row).map(([to, minutes]) => ({
            from,
            to,
            minutes,
          })),
        )
      : [{ from: "", to: "", minutes: 0 }],
  );
  const site =
    data.sites?.find((s: Row) => String(s.id) === selectedSite) || {};
  const existingSkill = record.skills?.find(
    (s: Row) => String(s.skill_id) === selectedSkill,
  );
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);
    const form = new FormData(e.currentTarget);
    const values: Row = Object.fromEntries(form);
    try {
      let result: Row | undefined;
      if (kind === "cancel") {
        await api(
          `/work-orders/${record.id}/cancel`,
          sendVersioned("POST", { note: values.note }, record.version),
        );
      } else if (kind === "plan") {
        const requirements = record.requirements.length
          ? record.requirements.map((r: Row) => ({
              skill_id: r.skill_id,
              min_level: Number(values[`level_${r.skill_id}`]),
              requires_certificate: r.requires_certificate,
            }))
          : [
              {
                skill_id: Number(values.skill_id),
                min_level: 3,
                requires_certificate: true,
              },
            ];
        result = await api(
          `/work-orders/${record.id}/planning`,
          sendVersioned("PUT", {
            appointment_start: zonedISO(values.start, record.site.timezone),
            appointment_end: zonedISO(values.end, record.site.timezone),
            duration_minutes: Number(values.duration),
            service_complexity: values.service_complexity,
            requirements,
            checklist: record.checklist,
          }, record.version),
        );
      } else if (kind === "profile") {
        const body = {
          base_location: values.base_location,
          service_region: values.service_region,
          timezone: values.timezone,
          work_hours: hours,
          holiday_work_dates: holidayApprovals.split(/[\s,;]+/).filter(Boolean),
          active: values.active === "true",
          ...(!record.id ? { user_id: Number(values.user_id) } : {}),
        };
        await api(
          record.id ? `/technicians/${record.id}` : "/technicians",
          record.id ? sendVersioned("PUT", body, record.version) : send("POST", body),
        );
      } else if (kind === "certificate") {
        await api(
          `/technicians/${record.id}/skills`,
          sendVersioned("PUT", {
            skill_id: Number(selectedSkill),
            level: Number(values.level),
            verified: values.verified === "true",
            certification: values.certification || null,
            valid_until: values.valid_until
              ? zonedISO(values.valid_until, record.timezone)
              : null,
          }, existingSkill?.version ?? 0),
        );
      } else if (kind === "availability" || kind === "leave") {
        await api(
          `/technicians/${record.id}/${kind}`,
          send("POST", {
            starts_at: zonedISO(values.start, record.timezone),
            ends_at: zonedISO(values.end, record.timezone),
            ...(kind === "leave" ? { reason: values.reason } : {}),
          }),
        );
      } else if (kind === "skill") {
        await api(
          "/skills",
          send("POST", {
            name: values.name,
            model_id: Number(values.model_id),
          }),
        );
      } else if (kind === "locations") {
        await api(
          `/sites/${selectedSite}/location`,
          sendVersioned("PUT", {
            location_code: values.location_code,
            timezone: values.timezone,
            service_region: values.service_region,
          }, site.version),
        );
      } else if (kind === "matrix") {
        const minutes: Row = {};
        for (const edge of edges) {
          if (!minutes[edge.from]) minutes[edge.from] = {};
          if (edge.to in minutes[edge.from])
            throw new Error("Aynı yöndeki yol süresi birden fazla tanımlanamaz.");
          minutes[edge.from][edge.to] = edge.minutes;
        }
        await api(
          "/travel-matrices",
          send("POST", {
            version: values.version,
            description: values.description,
            minutes,
          }),
        );
      }
      onSave(
        kind === "plan"
          ? "Planlama onaylandı; otomatik atama ve rezervasyon doğrulaması tamamlandı."
          : kind === 'profile' ? 'Çalışma profili ve tatil onayları kaydedildi; etkilenen rezervasyonlar incelemeye alındı.' : ['availability','leave'].includes(kind) ? 'Takvim aralığı kaydedildi ve denetim geçmişine işlendi.' : "Planlama yapılandırması kaydedildi ve denetim geçmişine işlendi.",
        result,
      );
    } catch (e) {
      setError(requestError(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="modal-body form-stack" onSubmit={submit}>
      {kind === "cancel" && (
        <>
          <p className="help">
            {record.reference} iş emrini ve etkin rezervasyonunu iptal etmek üzeresiniz. Önce gönderilmiş kanıtlar incelenmelidir. Bu işlem denetim geçmişine kaydedilir.
          </p>
          <Field name="İş emri iptal gerekçesi">
            <textarea name="note" required minLength={10} maxLength={2000} />
          </Field>
        </>
      )}
      {kind === "plan" && (
        <>
          <div className="template-note">
            {record.reference} · {record.machine}
            <span>{record.site.timezone}</span>
          </div>
          <p className="help">
            Müşterinin onayladığı randevu aralığını kullanın. Kaydetme, CP-SAT çözücüsünü çalıştırıp uygun atamayı rezerve eder. Eksik veya uygun olmayan bilgiler için gerekçeli istisna oluşturulur.
          </p>
          <div className="form-row">
            <Field name="Randevu başlangıcı">
              <input
                required
                type="datetime-local"
                name="start"
                defaultValue={localValue(
                  record.appointment_start,
                  record.site.timezone,
                )}
              />
            </Field>
            <Field name="Randevu bitişi">
              <input
                required
                type="datetime-local"
                name="end"
                defaultValue={localValue(
                  record.appointment_end,
                  record.site.timezone,
                )}
              />
            </Field>
          </div>
          <Field name="Servis karmaşıklığı">
            <select
              name="service_complexity"
              defaultValue={record.service_complexity || "STANDARD"}
            >
              {["LOW", "STANDARD", "HIGH"].map((level) => (
                <option key={level} value={level}>
                  {label(level)}
                </option>
              ))}
            </select>
          </Field>
          <Field name="Servis süresi (dakika)">
            <input
              name="duration"
              required
              type="number"
              min={15}
              max={480}
              defaultValue={record.duration_minutes}
            />
          </Field>
          <fieldset>
            <legend>Zorunlu makine yetkinlikleri</legend>
            {record.requirements.map((r: Row) => (
              <Field
                key={r.skill_id}
                name={`${text(data.skills.find((s: Row) => s.id === r.skill_id)?.name || `Beceri ${r.skill_id}`)} · asgari seviye`}
              >
                <input
                  name={`level_${r.skill_id}`}
                  type="number"
                  min={r.min_level}
                  max={5}
                  defaultValue={r.min_level}
                  required
                />
              </Field>
            ))}
            {!record.requirements.length && (
              <Field name="Zorunlu model becerisi">
                <select name="skill_id" required>
                  <option value="">Beceri seçin</option>
                  {data.skills.map((s: Row) => (
                    <option key={s.id} value={s.id}>
                      {text(s.name)}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            <p className="help">
              Doğrulanmış yetkinlik ve geçerli sertifika zorunludur. Planlama, özgün gereksinimleri azaltamaz.
            </p>
          </fieldset>
          <h3>Zorunlu servis kontrol listesi</h3>
          <ul className="checklist-readonly">
            {record.checklist.map((c: string) => (
              <li key={text(c)}>
                <ShieldCheck size={15} />
                {text(c)}
              </li>
            ))}
          </ul>
        </>
      )}
      {kind === "profile" && (
        <>
          {!record.id && (
            <Field name="Teknisyen hesabı">
              <select name="user_id" required>
                <option value="">Etkin teknisyen hesabı seçin</option>
                {data.accounts
                  .filter(
                    (a: Row) =>
                      !data.technicians.some((t: Row) => t.user_id === a.id),
                  )
                  .map((a: Row) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
              </select>
            </Field>
          )}
          <Field name="Başlangıç konum kodu">
            <input
              name="base_location"
              required
              maxLength={80}
              defaultValue={record.base_location || ""}
            />
          </Field>
          <Field name="Hizmet bölgesi">
            <input
              name="service_region"
              required
              maxLength={80}
              defaultValue={record.service_region || ""}
            />
          </Field>
          <Field name="Saat dilimi">
            <input
              name="timezone"
              required
              defaultValue={record.timezone || "Europe/Istanbul"}
            />
          </Field>
          <Field name="Profil durumu">
            <select name="active" defaultValue={String(record.active ?? true)}>
              <option value="true">Etkin</option>
              <option value="false">Devre dışı</option>
            </select>
          </Field>
          <fieldset>
            <legend>Haftalık çalışma saatleri</legend>
            <p className="help">Vardiya seçilen günde başlar. Bitiş başlangıçtan küçükse ertesi gün biter (22:00–06:00 gibi); eşit saatler geçersizdir. Komşu günlerdeki vardiyalar çakışamaz. Saat dilimi geçişindeki belirsiz veya var olmayan vardiya sınırları kullanılamaz.</p>
            {weekdays.map((day, i) => (
              <div className="working-day" key={day}>
                <label className="check-label">
                  <input
                    type="checkbox"
                    checked={!!hours[i]}
                    onChange={(e) => {
                      const next = { ...hours };
                      if (e.target.checked) next[i] = ["08:00", "17:00"];
                      else delete next[i];
                      setHours(next);
                    }}
                  />
                  {day}
                </label>
                {hours[i] && (
                  <>
                    <input
                      aria-label={`${day} başlangıç`}
                      type="time"
                      required
                      value={hours[i][0]}
                      onChange={(e) =>
                        setHours({
                          ...hours,
                          [i]: [e.target.value, hours[i][1]],
                        })
                      }
                    />
                    <input
                      aria-label={`${day} bitiş`}
                      type="time"
                      required
                      value={hours[i][1]}
                      onChange={(e) =>
                        setHours({
                          ...hours,
                          [i]: [hours[i][0], e.target.value],
                        })
                      }
                    />
                  </>
                )}
              </div>
            ))}
          </fieldset>
          <Field name="Tatil çalışma onayı tarihleri (YYYY-AA-GG)"><textarea rows={3} value={holidayApprovals} onChange={e => setHolidayApprovals(e.target.value)} /></Field>
          <p className="help">Her satıra bir onaylı tarih yazın. Tarih onayı tek başına çalışma günü veya uygunluk aralığı oluşturmaz. Gece vardiyası ya da yol süresi iki tatil tarihine dokunuyorsa ikisi de onaylanmalıdır.</p>
        </>
      )}
      {kind === "certificate" && (
        <>
          <p className="help">
            {record.name} · Tüm son geçerlilik zamanlarının saat dilimi: {record.timezone}. Doğrulama, yönetici hesabınızla kaydedilir. Yeterlilik değişiklikleri hemen kaydedilir; etkilenen rezervasyonlar yönetici incelemesi gerektirir.
          </p>
          <Field name="Makine becerisi">
            <select
              value={selectedSkill}
              onChange={(e) => setSelectedSkill(e.target.value)}
              required
            >
              {data.skills.map((s: Row) => (
                <option key={s.id} value={s.id}>
                  {text(s.name)}
                </option>
              ))}
            </select>
          </Field>
          <div className="form-stack" key={selectedSkill}>
            <Field name="Yetkinlik seviyesi">
              <input
                name="level"
                type="number"
                min={1}
                max={5}
                required
                defaultValue={existingSkill?.level || 1}
              />
            </Field>
            <Field name="Doğrulama">
              <select
                name="verified"
                defaultValue={String(!!existingSkill?.verified_by)}
              >
                <option value="false">Doğrulanmadı</option>
                <option value="true">Yönetici doğruladı</option>
              </select>
            </Field>
            <Field name="Sertifika referansı">
              <input
                name="certification"
                maxLength={160}
                defaultValue={existingSkill?.certification || ""}
              />
            </Field>
            <Field name="Sertifika son geçerlilik tarihi">
              <input
                name="valid_until"
                type="datetime-local"
                defaultValue={localValue(
                  existingSkill?.valid_until,
                  record.timezone,
                )}
              />
            </Field>
          </div>
        </>
      )}
      {(kind === "availability" || kind === "leave") && (
        <>
          <p className="help">
            {record.name} · {record.timezone}. Başlangıç aralığa dahildir; bitiş dahil değildir. Gece aralığında bitiş için ertesi günün tarihini seçin. Uygunluk kaydı vardiya, tatil onayı ve izin kontrollerini kaldırmaz.
          </p>
          <Field name="Aralık başlangıcı">
            <input type="datetime-local" name="start" required />
          </Field>
          <Field name="Aralık bitişi">
            <input type="datetime-local" name="end" required />
          </Field>
          {kind === "leave" && (
            <Field name="İzin gerekçesi">
              <input name="reason" minLength={5} maxLength={200} required />
            </Field>
          )}
        </>
      )}
      {kind === "skill" && (
        <>
          <Field name="Beceri adı">
            <input name="name" minLength={3} maxLength={120} required />
          </Field>
          <Field name="Makine modeli">
            <select name="model_id" required>
              <option value="">Model seçin</option>
              {data.models.map((m: Row) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </Field>
        </>
      )}
      {kind === "locations" && (
        <>
          <Field name="Tesis">
            <select
              value={selectedSite}
              onChange={(e) => setSelectedSite(e.target.value)}
            >
              {data.sites.map((s: Row) => (
                <option key={s.id} value={s.id}>
                  {text(s.name)}
                </option>
              ))}
            </select>
          </Field>
          <div key={selectedSite} className="form-stack">
            <Field name="Konum kodu">
              <input
                name="location_code"
                required
                defaultValue={site.location_code || ""}
              />
            </Field>
            <Field name="Tesis saat dilimi">
              <input
                name="timezone"
                required
                defaultValue={site.timezone || "Europe/Istanbul"}
              />
            </Field>
            <Field name="Hizmet bölgesi">
              <input
                name="service_region"
                required
                defaultValue={site.service_region || ""}
              />
            </Field>
          </div>
          <p className="help">
            Konum kodunun yayımlanmış yol süresi matrisinde yönlü kayıtları olmalıdır. Eksik yönler güvenli biçimde kapsam dışında tutulur.
          </p>
        </>
      )}
      {kind === "matrix" && (
        <>
          <p className="help">
            Yeni ve değiştirilemez bir sürüm yayımlayın. Her yön bağımsızdır; sentetik tahmini dakika değerleri kullanın. Bunlar ölçülmüş sürüş süreleri değildir.
          </p>
          <Field name="Matris sürümü">
            <input
              name="version"
              required
              minLength={3}
              maxLength={80}
              placeholder="marmara-yol-sureleri-v2"
            />
          </Field>
          <Field name="Tahmin açıklaması">
            <textarea
              name="description"
              required
              minLength={10}
              maxLength={300}
              defaultValue="SENTETİK VERİ: tekrarlanabilir, yönlü tahmini yol süreleri (dakika)."
            />
          </Field>
          {edges.map((edge, i) => (
            <div className="matrix-edge" key={i}>
              <Field name={`Başlangıç ${i + 1}`}>
                <input
                  required
                  value={edge.from}
                  onChange={(e) =>
                    setEdges(
                      edges.map((v, n) =>
                        n === i ? { ...v, from: e.target.value } : v,
                      ),
                    )
                  }
                />
              </Field>
              <Field name={`Varış ${i + 1}`}>
                <input
                  required
                  value={edge.to}
                  onChange={(e) =>
                    setEdges(
                      edges.map((v, n) =>
                        n === i ? { ...v, to: e.target.value } : v,
                      ),
                    )
                  }
                />
              </Field>
              <Field name={`Dakika ${i + 1}`}>
                <input
                  type="number"
                  min={0}
                  max={1440}
                  required
                  value={edge.minutes}
                  onChange={(e) =>
                    setEdges(
                      edges.map((v, n) =>
                        n === i ? { ...v, minutes: Number(e.target.value) } : v,
                      ),
                    )
                  }
                />
              </Field>
              <button
                type="button"
                className="text-button danger"
                onClick={() => setEdges(edges.filter((_, n) => n !== i))}
              >
                Kaldır
              </button>
            </div>
          ))}
          <button
            type="button"
            className="secondary"
            onClick={() =>
              setEdges([...edges, { from: "", to: "", minutes: 0 }])
            }
          >
            <Plus size={15} />
            Yönlü yol süresi ekle
          </button>
        </>
      )}
      <ErrorMessage message={error} />
      <button className="primary full" disabled={busy}>
        {busy
          ? "Doğrulanıyor…"
          : kind === "plan"
            ? "Onayla ve otomatik ata"
            : kind === "matrix"
              ? "Matris sürümünü yayımla"
              : kind === "cancel"
                ? "İş emrini iptal et"
                : kind === 'profile' ? 'Çalışma profilini kaydet' : kind === 'availability' ? 'Uygunluk aralığını kaydet' : kind === 'leave' ? 'İzni kaydet' : "Yapılandırmayı kaydet"}
        <Check size={15} />
      </button>
    </form>
  );
}
