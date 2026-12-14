import {text, number, date} from '../locale';
import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Check,
  ClipboardList,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { api, send, label, type Row, type User } from "../api";
import { TableScroll, Badge, ErrorMessage, Field, Modal } from "../components";
import HolidayCalendar from './HolidayCalendar';

const methods = [
  "B1_FIRST_FEASIBLE",
  "B2_NEAREST_ELIGIBLE",
  "B3_EARLIEST_FEASIBLE",
  "B4_CP_SAT",
];
const weekdays = [
  "Pazartesi",
  "Salı",
  "Çarşamba",
  "Perşembe",
  "Cuma",
  "Cumartesi",
  "Pazar",
];
const unresolved = [
  "PARTS_REQUIRED",
  "SPECIALIST_REQUIRED",
  "ACCESS_BLOCKED",
  "FAULT_NOT_REPRODUCED",
  "SAFETY_CONCERN",
];
import { formatTime } from "./fieldTime";
import Configuration from "./DispatchConfiguration";
import RunDetail from "./DispatchRun";
import VisitDetail from "./ServiceVisit";
export default function Scheduling({
  page,
  user,
  revision,
  onNotice,
  onNavigate,
  focusOrder,
  onClearFocus,
}: {
  page: string;
  user: User;
  revision: number;
  onNotice: (s: string) => void;
  onNavigate: (s: string) => void;
  focusOrder?: number | null;
  onClearFocus?: () => void;
}) {
  const staff = user.role !== "TECHNICIAN";
  const [data, setData] = useState<Row>({}),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [refresh, setRefresh] = useState(0),
    [busy, setBusy] = useState(false);
  const [selection, setSelection] = useState<number[]>([]),
    [method, setMethod] = useState("B4_CP_SAT"),
    [automatic, setAutomatic] = useState(true);
  const [modal, setModal] = useState<{ kind: string; record?: Row } | null>(
      null,
    ),
    [run, setRun] = useState<Row | null>(null),
    [visit, setVisit] = useState<Row | null>(null);
  const [statusFilter, setStatusFilter] = useState("ALL"),
    [query, setQuery] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      api<Row[]>("/technicians"),
      api<Row[]>("/skills"),
      api<Row[]>("/visits"),
      ...(staff
        ? [
            api<Row[]>("/scheduling/orders"),
            api<Row[]>("/dispatch/runs"),
            api<Row[]>("/travel-matrices"),
            api<Row[]>("/models"),
            api<Row[]>("/sites"),
            api<Row[]>("/technician-users"),
            api<Row[]>("/scheduling/qualification-attention"),
          ]
        : []),
    ])
      .then(
        ([
          technicians,
          skills,
          visits,
          orders = [],
          runs = [],
          matrices = [],
          models = [],
          sites = [],
          accounts = [],
          qualificationAttention = [],
        ]) => {
          if (active)
            setData({
              technicians,
              skills,
              visits,
              orders,
              runs,
              matrices,
              models,
              sites,
              accounts,
              qualificationAttention,
            });
        },
      )
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [revision, refresh, staff, page]);
  useEffect(() => {
    setStatusFilter("ALL");
    setQuery("");
  }, [page]);
  function saved(message: string) {
    setModal(null);
    setRefresh((v) => v + 1);
    onNotice(message);
  }
  async function action(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function dispatch() {
    await action(async () => {
      const result = await api(
        "/dispatch/runs",
        send("POST", {
          work_order_ids: selection,
          method,
          automatic_booking: automatic,
        }),
      );
      setRun(result);
      setRefresh((v) => v + 1);
      onNotice(
        automatic
          ? "Atama tamamlandı; doğrulanmış rezervasyon sonuçları hazır."
          : "Karşılaştırma tamamlandı. Öneriler rezerve edilmedi.",
      );
      setSelection([]);
    });
  }
  const orders: Row[] = (data.orders || []).filter(
      (o: Row) => !focusOrder || o.id === focusOrder,
    ),
    visits: Row[] = data.visits || [];
  const filteredVisits = visits.filter(
    (v) =>
      (!focusOrder || v.work_order.id === focusOrder) &&
      (statusFilter === "ALL" || v.status === statusFilter) &&
      `${v.work_order.reference} ${v.machine} ${v.technician} ${v.site}`
        .toLocaleLowerCase("tr-TR")
        .includes(query.toLocaleLowerCase("tr-TR")),
  );
  if (loading && !data.technicians)
    return (
      <section className="panel empty" role="status">
        Güncel saha servis verileri yükleniyor…
      </section>
    );
  return (
    <div className="scheduling">
      <ErrorMessage message={error} />
      {focusOrder && (
        <div className="notice" role="status">
          Seçili iş emri:{" "}
          {data.orders?.find((o: Row) => o.id === focusOrder)?.reference ||
            `#${focusOrder}`}
          <button className="text-button" onClick={onClearFocus}>
            Tüm iş emirlerini göster
          </button>
        </div>
      )}
      <div className="scheduling-actions">
        <span className="help">
          SENTETİK VERİ ·{" "}
          {staff
            ? "Güncel operasyonel veritabanı"
            : "Size atanmış servis kayıtları"}
        </span>
        <button
          className="text-button"
          onClick={() => setRefresh((v) => v + 1)}
          disabled={loading}
        >
          <RefreshCw size={14} />
          {loading ? "Yenileniyor…" : "Yenile"}
        </button>
      </div>
      {staff && !!data.qualificationAttention?.length && (
        <section className="panel" aria-label="Yeterlilik incelemesi">
          <div className="panel-heading">
            <div>
              <h2>Onaylı rezervasyonlar inceleme gerektiriyor</h2>
              <p>
                Güncel yeterlilik, çalışma saati, konum veya yol bilgileri bu
                ziyaretleri karşılamıyor. Kaynak kaydını inceleyin veya rezervasyonu
                iptal ederek takip ziyareti planlayın.
              </p>
            </div>
          </div>
          <TableScroll label="İnceleme bekleyen rezervasyonlar">
            <table>
              <thead>
                <tr>
                  <th>REZERVASYON / İŞ EMRİ</th>
                  <th>TEKNİSYEN</th>
                  <th>İNCELEME GEREKÇESİ</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.qualificationAttention.map((row: Row) => (
                  <tr key={row.booking_id}>
                    <td>
                      Rezervasyon #{row.booking_id}
                      <span className="cell-secondary">
                        {row.visit.work_order.reference} · {row.visit.machine}
                      </span>
                    </td>
                    <td>{row.visit.technician}</td>
                    <td>
                      {(row.reason_messages || row.reasons.map((reason: string) => label(reason))).join(" ")}
                      <span className="cell-secondary">
                        Kontrol edilen bitiş: {formatTime(row.required_until, row.visit.site_timezone)}
                      </span>
                    </td>
                    <td>
                      <button className="text-button" onClick={() => setVisit(row.visit)}>
                        Rezervasyonu incele
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        </section>
      )}
      {["dispatch", "exceptions"].includes(page) && staff && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>
                {page === "exceptions"
                  ? "Planlama istisnaları"
                  : "Akıllı atama panosu"}
              </h2>
              <p>
                Bugün ve sonraki iş günü · 15 dakikalık zaman aralıkları · Tüm rezervasyon önerileri bağımsız olarak doğrulanır.
              </p>
            </div>
            <div className="button-row">
              <button
                className="secondary"
                onClick={() => setModal({ kind: "locations" })}
              >
                Tesis konumları
              </button>
              <button
                className="secondary"
                onClick={() => setModal({ kind: "matrix" })}
              >
                Yol süresi matrisi
              </button>
            </div>
          </div>
          {page === "dispatch" && (
            <div className="dispatch-controls">
              <Field name="Atama yöntemi">
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value)}
                >
                  {methods.map((m) => (
                    <option key={m} value={m}>
                      {label(m)}
                    </option>
                  ))}
                </select>
              </Field>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={automatic}
                  onChange={(e) => setAutomatic(e.target.checked)}
                />
                Doğrulanmış seçimleri otomatik rezerve et
              </label>
              <button
                className="primary"
                onClick={dispatch}
                disabled={busy || !selection.length || selection.length > 10}
              >
                {busy
                  ? "Değerlendiriliyor…"
                  : `${selection.length ? number(selection.length) : "Seçili"} iş emrini ata`}
                <ArrowRight size={15} />
              </button>
            </div>
          )}
          <div
            className="table-scroll"
            role="region"
            aria-label="İş emri takvimi"
            tabIndex={0}
          >
            <table
              className={page === "dispatch" ? "dispatch-orders" : undefined}
            >
              <thead>
                <tr>
                  {page === "dispatch" && <th>SEÇ</th>}
                  <th>İŞ EMRİ / MAKİNE</th>
                  <th>ÖNCELİK</th>
                  <th>SERVİS ARALIĞI</th>
                  <th>DURUM / İSTİSNA</th>
                  <th>İŞLEM</th>
                </tr>
              </thead>
              <tbody>
                {orders
                  .filter((o) => page !== "exceptions" || o.scheduling_reason)
                  .map((o) => (
                    <tr key={o.id}>
                      {page === "dispatch" && (
                        <td>
                          <input
                            aria-label={`${o.reference} seç`}
                            type="checkbox"
                            disabled={
                              !["OPEN", "FOLLOW_UP_REQUIRED"].includes(o.status)
                            }
                            checked={selection.includes(o.id)}
                            onChange={(e) =>
                              setSelection(
                                e.target.checked
                                  ? [...selection, o.id]
                                  : selection.filter((id) => id !== o.id),
                              )
                            }
                          />
                        </td>
                      )}
                      <td>
                        <strong>{o.reference}</strong>
                        <span className="cell-secondary">
                          {o.machine} · {o.summary}
                        </span>
                      </td>
                      <td>{label(o.manager_priority)}</td>
                      <td>
                        {formatTime(o.appointment_start, o.site.timezone)}
                        <span className="cell-secondary">
                          Bitiş {formatTime(o.appointment_end, o.site.timezone)}{" "}
                          · {o.duration_minutes} dk · {o.site.timezone}
                        </span>
                      </td>
                      <td>
                        <Badge value={o.status} />
                        {o.scheduling_reason && (
                          <span className="cell-secondary exception-code">
                            {label(o.scheduling_reason)}
                          </span>
                        )}
                      </td>
                      <td className="order-actions">
                        {["OPEN", "FOLLOW_UP_REQUIRED"].includes(o.status) && (
                          <button
                            className="text-button"
                            onClick={() =>
                              setModal({ kind: "plan", record: o })
                            }
                          >
                            Planla ve otomatik ata
                            <ArrowRight size={14} />
                          </button>
                        )}
                        {!["CLOSED", "CANCELLED", "AWAITING_REVIEW"].includes(
                          o.status,
                        ) && (
                          <button
                            className="text-button danger"
                            onClick={() =>
                              setModal({ kind: "cancel", record: o })
                            }
                          >
                            İş emrini iptal et
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          {!orders.filter((o) => page !== "exceptions" || o.scheduling_reason)
            .length && (
            <div className="empty">
              {page === "exceptions"
                ? "Planlama istisnası yok."
                : "İş emri oluşturmak için bir servis talebini kabul edin."}
            </div>
          )}
          {page === "dispatch" && (
            <div className="panel-heading">
              <p>
                Güncel matris:{" "}
                {data.matrices?.[0]?.version ||
                  "Eksik — atamadan önce yol süresi verilerini yayımlayın."}{" "}
                · Yol maliyeti; tahmini gidiş ve dönüş süreleriyle mevcut günlük servis iş yükünün toplamıdır.
              </p>
            </div>
          )}
        </section>
      )}
      {page === "dispatch" && staff && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Atama geçmişi</h2>
              <p>
                Sürümlü girdi kanıtları, çözücü aşamaları, temel yöntem karşılaştırmaları ve kapsam dışı bırakma nedenleri.
              </p>
            </div>
          </div>
          <TableScroll label="Atama geçmişi">
            <table>
              <thead>
                <tr>
                  <th>ÇALIŞTIRMA</th>
                  <th>YÖNTEM</th>
                  <th>ÇÖZÜCÜ DURUMU</th>
                  <th>POLİTİKA</th>
                  <th>OLUŞTURULMA</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.runs?.map((r: Row) => (
                  <tr key={r.id}>
                    <td>Çalıştırma #{r.id}</td>
                    <td>{label(r.method)}</td>
                    <td>
                      <Badge value={label(r.solver_status)} />
                      {r.fallback_used && (
                        <span className="cell-secondary">
                          Güvenli ve tekrarlanabilir yedek yöntem kullanıldı
                        </span>
                      )}
                    </td>
                    <td>{r.policy_version}</td>
                    <td>{formatTime(r.created_at)}</td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() =>
                          action(async () =>
                            setRun(await api(`/dispatch/runs/${r.id}`)),
                          )
                        }
                      >
                        Çalıştırmayı incele
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!data.runs?.length && (
              <div className="empty">Henüz atama çalıştırması yok.</div>
            )}
          </TableScroll>
        </section>
      )}
      {page === "results" && staff && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Otomatik rezervasyon sonuçları</h2>
              <p>
                Burada yalnızca bağımsız doğrulamadan geçerek kaydedilen rezervasyonlar görünür.
              </p>
            </div>
          </div>
          <TableScroll label="Rezervasyon listesi">
            <table>
              <thead>
                <tr>
                  <th>REZERVASYON / İŞ EMRİ</th>
                  <th>TEKNİSYEN</th>
                  <th>RANDEVU</th>
                  <th>REZERVASYON DURUMU</th>
                  <th>ZİYARET DURUMU</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visits.map((v) => (
                  <tr key={v.id}>
                    <td>
                      Rezervasyon #{v.booking.id}
                      <span className="cell-secondary">
                        {v.work_order.reference} · {v.machine}
                      </span>
                    </td>
                    <td>{v.technician}</td>
                    <td>
                      {formatTime(v.booking.starts_at, v.site_timezone)}
                      <span className="cell-secondary">{v.site_timezone}</span>
                    </td>
                    <td>
                      <Badge value={v.booking.status} />
                    </td>
                    <td>
                      <Badge value={v.status} />
                    </td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() => setVisit(v)}
                      >
                        Ziyareti görüntüle
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!visits.length && (
              <div className="empty">
                Henüz onaylanmış otomatik rezervasyon yok.
              </div>
            )}
          </TableScroll>
        </section>
      )}
      {page === "technicians" && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Teknisyen becerileri ve sertifikaları</h2>
              <p>
                Rol erişimi ve doğrulanmış makine yetkinliği ayrı değerlendirilir.
              </p>
            </div>
            {staff && (
              <div className="button-row">
                <button
                  className="secondary"
                  onClick={() => setModal({ kind: "skill" })}
                >
                  Beceri ekle
                </button>
                <button
                  className="primary"
                  onClick={() => setModal({ kind: "profile" })}
                >
                  <Plus size={15} />
                  Teknisyen profili
                </button>
              </div>
            )}
          </div>
          <div className="technician-list">
            {data.technicians?.map((t: Row) => (
              <article className="technician-record" key={t.id}>
                <div className="technician-heading">
                  <div>
                    <h3>{t.name}</h3>
                    <p>
                      {text(t.home_location ||
                        t.base_location ||
                        "Başlangıç konumu eksik")}{" "}
                      · {t.service_region || "Hizmet bölgesi eksik"} · {t.timezone}
                    </p>
                  </div>
                  {staff && (
                    <div className="button-row">
                      <button
                        className="text-button"
                        onClick={() => setModal({ kind: "profile", record: t })}
                      >
                        Profili düzenle
                      </button>
                      <button
                        className="secondary"
                        onClick={() =>
                          setModal({ kind: "certificate", record: t })
                        }
                      >
                        Yetkinliği yönet
                      </button>
                    </div>
                  )}
                </div>
                <TableScroll label="Yetkinlik kayıtları">
                  <table>
                    <thead>
                      <tr>
                        <th>BECERİ</th>
                        <th>SEVİYE</th>
                        <th>DOĞRULAMA</th>
                        <th>SERTİFİKA</th>
                        <th>SON GEÇERLİLİK</th>
                      </tr>
                    </thead>
                    <tbody>
                      {t.skills.map((s: Row) => (
                        <tr key={s.skill_id}>
                          <td>{text(s.name)}</td>
                          <td>{s.level} / 5</td>
                          <td>
                            <Badge
                              value={
                                s.verified_by && s.verified_at
                                  ? "VERIFIED"
                                  : "UNVERIFIED"
                              }
                            />
                          </td>
                          <td>{s.certification || "Eksik"}</td>
                          <td>
                            {formatTime(s.valid_until, t.timezone)}
                            {s.valid_until &&
                              new Date(s.valid_until) < new Date() && (
                                <span className="exception-code">Süresi doldu</span>
                              )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!t.skills.length && (
                    <p className="empty">Doğrulanmış yetkinlik kaydı yok.</p>
                  )}
                </TableScroll>
              </article>
            ))}
          </div>
        </section>
      )}
      {page === "availability" && (
        <section className="panel">
          {staff && <HolidayCalendar onSaved={saved} />}
          <div className="panel-heading">
            <div>
              <h2>Teknisyen uygunluğu</h2>
              <p>
                Rezervasyona uygun aralıklar, haftalık çalışma takvimi ve izinlerle birlikte kontrol edilir. Tüm saatler teknisyenin saat dilimindedir.
              </p>
            </div>
          </div>
          <div className="technician-list">
            {data.technicians?.map((t: Row) => (
              <article className="technician-record" key={t.id}>
                <div className="technician-heading">
                  <div>
                    <h3>{t.name}</h3>
                    <p>
                      {t.timezone} ·{" "}
                      {Object.entries(t.work_hours)
                        .map(
                          ([day, hours]) =>
                            `${weekdays[Number(day)].slice(0, 3)} ${(hours as string[]).join("–")}${(hours as string[])[1] < (hours as string[])[0] ? ' (+1 gün)' : ''}`,
                        )
                        .join(" · ") || "Çalışma takvimi tanımlanmamış"}
                    </p>
                    <p>Tatil çalışma onayı: {(t.holiday_work_dates || []).map(date).join(', ') || 'Yok'}</p>
                  </div>
                  {staff && (
                    <div className="button-row">
                      <button
                        className="secondary"
                        onClick={() =>
                          setModal({ kind: "availability", record: t })
                        }
                      >
                        Uygunluk ekle
                      </button>
                      <button
                        className="secondary"
                        onClick={() => setModal({ kind: "leave", record: t })}
                      >
                        İzin kaydet
                      </button>
                    </div>
                  )}
                </div>
                <div className="interval-grid">
                  <div>
                    <h3>Rezervasyona uygun aralıklar</h3>
                    {t.availability.map((a: Row) => (
                      <div className="interval" key={a.id}>
                        <span>
                          {formatTime(a.starts_at, t.timezone)} →{" "}
                          {formatTime(a.ends_at, t.timezone)}
                        </span>
                        {staff && (
                          <button
                            className="text-button danger"
                            disabled={busy}
                            onClick={() =>
                              action(async () => {
                                await api(`/availability/${a.id}`, {
                                  method: "DELETE",
                                });
                                saved("Uygunluk kaldırıldı ve denetim geçmişine işlendi.");
                              })
                            }
                          >
                            Kaldır
                          </button>
                        )}
                      </div>
                    ))}
                    {!t.availability.length && (
                      <p className="help">Rezervasyona uygun aralık yok.</p>
                    )}
                  </div>
                  <div>
                    <h3>İzin</h3>
                    {t.leave.map((a: Row) => (
                      <div className="interval" key={a.id}>
                        <span>
                          {formatTime(a.starts_at, t.timezone)} →{" "}
                          {formatTime(a.ends_at, t.timezone)}
                          <small>{a.reason}</small>
                        </span>
                        {staff && (
                          <button
                            className="text-button danger"
                            disabled={busy}
                            onClick={() =>
                              action(async () => {
                                await api(`/leave/${a.id}`, {
                                  method: "DELETE",
                                });
                                saved("İzin kaldırıldı ve denetim geçmişine işlendi.");
                              })
                            }
                          >
                            Kaldır
                          </button>
                        )}
                      </div>
                    ))}
                    {!t.leave.length && (
                      <p className="help">Kayıtlı izin yok.</p>
                    )}
                  </div>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      {["visits", "schedule"].includes(page) && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>
                {staff
                  ? "Ziyaret doğrulama ve takip"
                  : "Servis takvimim"}
              </h2>
              <p>
                {staff
                  ? "Gönderilmiş kanıtları inceleyin, düzeltme isteyin veya sonucu doğrulayın. Çözülemeyen işler özgün iş emri altında kalır."
                  : "Burada yalnızca teknisyen profilinize atanmış ziyaretler görünür."}
              </p>
            </div>
          </div>
          <div className="table-toolbar">
            <Field name="Ziyaret durumu">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                {[
                  "ALL",
                  "SCHEDULED",
                  "TRAVELING",
                  "ON_SITE",
                  "SUBMITTED",
                  "RETURNED",
                  "VERIFIED",
                  "CANCELLED",
                ].map((s) => (
                  <option key={s} value={s}>
                    {label(s)}
                  </option>
                ))}
              </select>
            </Field>
            <label className="search">
              <input
                aria-label="Ziyaret ara"
                value={query}
                placeholder="İş emri veya makine ara…"
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
          </div>
          <TableScroll label="Ziyaret listesi">
            <table className={!staff ? "technician-visits" : undefined}>
              <thead>
                <tr>
                  <th>İŞ EMRİ / MAKİNE</th>
                  {staff && <th>TEKNİSYEN</th>}
                  <th>RANDEVU</th>
                  <th>TESİS</th>
                  <th>ZİYARET DURUMU</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filteredVisits.map((v) => (
                  <tr key={v.id}>
                    <td data-label="İş emri / ekipman">
                      <strong>{v.work_order.reference}</strong>
                      <span className="cell-secondary">
                        {v.machine} · {v.summary}
                      </span>
                    </td>
                    {staff && <td>{v.technician}</td>}
                    <td data-label="Randevu">
                      {formatTime(v.booking.starts_at, v.site_timezone)}
                      <span className="cell-secondary">
                        {formatTime(v.booking.ends_at, v.site_timezone)} ·{" "}
                        {v.site_timezone}
                      </span>
                    </td>
                    <td data-label="Tesis">{v.site}</td>
                    <td data-label="Ziyaret durumu">
                      <Badge value={v.status} />
                    </td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() => setVisit(v)}
                      >
                        {staff && v.status === "SUBMITTED"
                          ? "Ziyareti incele"
                          : "Ziyareti aç"}
                        <ArrowRight size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!filteredVisits.length && (
              <div className="empty">
                <ClipboardList />
                <h3>Bu görünümde ziyaret yok</h3>
                <p>
                  {staff
                    ? "Servis ziyareti oluşturulmadan önce kabul edilen iş için doğrulanmış rezervasyon gerekir."
                    : "Onaylanmış atamalar burada otomatik görünür."}
                </p>
              </div>
            )}
          </TableScroll>
        </section>
      )}
      {modal && (
        <Modal
          title={
            {
              plan: "Servis planlamasını onayla",
              cancel: "İş emrini iptal et",
              profile: "Teknisyen çalışma profili",
              certificate: "Beceriler ve sertifika",
              availability: "Uygunluk aralığı ekle",
              leave: "Teknisyen izni kaydet",
              skill: "Makine becerisi ekle",
              locations: "Tesis konum ayarları",
              matrix: "Yönlü yol süresi matrisi yayımla",
            }[modal.kind] || "Planlamayı yönet"
          }
          close={() => setModal(null)}
          locale='tr'
        >
          <Configuration
            kind={modal.kind}
            record={modal.record}
            data={data}
            onSave={(message, result) => {
              saved(message);
              if (result) setRun(result);
            }}
          />
        </Modal>
      )}
      {run && (
        <Modal title={`Atama çalıştırması #${run.id}`} close={() => setRun(null)}>
          <RunDetail
            run={run}
            data={data}
            onOverride={async (id, note) => {
              await api(
                `/dispatch/candidates/${id}/override`,
                send("POST", { note }),
              );
              setRun(await api(`/dispatch/runs/${run.id}`));
              setRefresh((v) => v + 1);
              onNotice(
                "Yönetici seçimi bağımsız olarak doğrulandı ve rezerve edildi.",
              );
            }}
          />
        </Modal>
      )}
      {visit && (
        <Modal
          title={`Servis ziyareti #${visit.id}`}
          description={`${visit.work_order.reference} · ${visit.machine}`}
          close={() => setVisit(null)}
        >
          <VisitDetail
            initial={visit}
            staff={staff}
            onChange={(value) => {
              setVisit(value);
              setRefresh((v) => v + 1);
              onNotice(value.id !== visit.id ? 'Atama değişikliği kaydedildi; eski rezervasyon geçmişi korundu.' : "Servis işlemi kaydedildi ve denetim geçmişine işlendi.");
            }}
            onFollowup={(orderId) => {
              setVisit(null);
              action(async () => {
                const current = await api<Row[]>("/scheduling/orders");
                const order = current.find((o) => o.id === orderId);
                if (!order || order.status !== "FOLLOW_UP_REQUIRED")
                  throw new Error("İş emri artık takip planlamasına uygun değil. Listeyi yenileyin.");
                setModal({ kind: "plan", record: order });
              });
            }}
          />
        </Modal>
      )}
    </div>
  );
}
