import {text, number, percentage, date} from '../locale';
import {responseError} from '../api';
import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  FileCheck2,
  ShieldCheck,
  History,
  Info,
  RefreshCw,
} from "lucide-react";
import { api, send, label, type Row, type User } from "../api";
import { Badge, ErrorMessage, Field, Modal } from "../components";
import { formatTime } from "./fieldTime";

function defaultPeriod() {
  const today = new Date();
  return {
    start: new Date(
      Date.UTC(today.getUTCFullYear(), today.getUTCMonth() - 1, 1),
    )
      .toISOString()
      .slice(0, 10),
    end: new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), 1))
      .toISOString()
      .slice(0, 10),
  };
}
export function displayMetric(metric: Row) {
  return metric.value === null ? 'Hesaplanamadı' : metric.unit === 'percent' ? percentage(metric.value) : `${number(metric.value)}${metric.unit === 'rating / 5' ? ' / 5' : ''}`;
}
// Presentation only: calculations and immutable backend snapshots are unchanged.
export function metricBasis(metric: Row) {
  const n = metric.numerator,
    d = metric.denominator;
  switch (metric.key) {
    case "verified_visits":
      return `${number(n)} yönetici tarafından doğrulanmış ziyaret`;
    case "customer_feedback":
      return `${number(d)} kimliği doğrulanmış müşteri yanıtı · ${number(n)} toplam değerlendirme puanı`;
    case "resolution_rate":
      return `${number(d)} belgelenmiş sonuçta ${number(n)} kanıtla desteklenen çözüm`;
    case "appointment_adherence":
      return `${number(d)} kanıtlı ziyarette ${number(n)} randevu aralığında varış`;
    case "documentation":
      return `${number(d)} doğrulanmış ziyarette ${number(n)} eksiksiz rapor`;
    case "procedure_compliance":
      return `${number(d)} kayıtlı kontrol maddesinde ${number(n)} başarılı madde`;
    default:
      return `${number(d)} uygun kayıtta ${number(n)} kayıt`;
  }
}
export function metricSupport(metric: Row) {
  const unit = metric.key === "customer_feedback" ? "yanıt" : "ziyaret";
  return `Kanıt: ${number(metric.supporting_visit_count)} ${unit} · Asgari ${number(metric.minimum_evidence)}`;
}
export default function Analytics({ user }: { user: User }) {
  const [subjects, setSubjects] = useState<Row[]>([]),
    [selected, setSelected] = useState(""),
    [period, setPeriod] = useState(defaultPeriod),
    [version, setVersion] = useState("service-evidence-v1");
  const [snapshots, setSnapshots] = useState<Row[]>([]),
    [snapshot, setSnapshot] = useState<Row | null>(null),
    [metric, setMetric] = useState<Row | null>(null),
    [evidence, setEvidence] = useState<Row | null>(null),
    [versions, setVersions] = useState<string[]>([]);
  const [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [loadedScope, setLoadedScope] = useState("");
  const scopeKey = `${selected}|${period.start}|${period.end}|${version}`;
  const subject = subjects.find((s) => String(s.id) === selected),
    timezone = subject?.timezone || "Europe/Istanbul";
  useEffect(() => {
    let active = true;
    Promise.all([api<Row[]>("/reports/subjects"), api("/reports/capabilities")])
      .then(([list, cap]) => {
        if (active) {
          const sorted = list.sort((a, b) => a.name.localeCompare(b.name, "tr-TR"));
          setSubjects(sorted);
          setSelected(String(sorted[0]?.id || ""));
          setVersions(cap.formula_versions);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!selected) return;
    let active = true;
    setLoading(true);
    setError("");
    setSnapshot(null);
    setNotice("");
    api<Row[]>(`/reports/technicians/${selected}/snapshots`)
      .then(async (history) => {
        if (!active) return;
        setSnapshots(history);
        const match = history.find(
          (s) =>
            s.period_start.slice(0, 10) === period.start &&
            s.period_end.slice(0, 10) === period.end &&
            s.formula_version === version,
        );
        if (match) {
          const report = await api(`/reports/snapshots/${match.id}`);
          if (active) setSnapshot(report);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) {
          setLoading(false);
          setLoadedScope(scopeKey);
        }
      });
    return () => {
      active = false;
    };
  }, [selected, period.start, period.end, version]);
  async function generate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const value = await api(
        "/reports/snapshots",
        send("POST", {
          technician_id: Number(selected),
          period_start: period.start + "T00:00:00Z",
          period_end: period.end + "T00:00:00Z",
          formula_version: version,
        }),
      );
      setSnapshot(value);
      setNotice(
        value.reused
          ? "Kanıt ve formül değişmediği için mevcut rapor anlık görüntüsü kullanıldı."
          : `Doğrulanmış kanıtlardan değiştirilemez rapor revizyonu ${number(value.revision)} oluşturuldu.`,
      );
      setSnapshots(
        await api<Row[]>(`/reports/technicians/${selected}/snapshots`),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function read(id: number) {
    setBusy(true);
    setError("");
    try {
      setSnapshot(await api(`/reports/snapshots/${id}`));
      setNotice(
        "Geçmiş rapor anlık görüntüsü yüklendi. Kanıtlar yeniden hesaplanmadı.",
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function source(visitId: number) {
    setBusy(true);
    setError("");
    try {
      setEvidence(
        await api(`/reports/snapshots/${snapshot!.id}/evidence/${visitId}`),
      );
      setMetric(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function download(format: string) {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(
        `/api/reports/snapshots/${snapshot!.id}/export?format=${format}`,
        { credentials: "same-origin" },
      );
      if (!response.ok) {
        throw await responseError(response);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `teknisyen-raporu-${snapshot!.id}.${format}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const metrics: Row[] = snapshot?.report.metrics || [];
  return (
    <div className="analytics-workspace">
      <section className="privacy-strip">
        <ShieldCheck size={18} />
        <div>
          <strong>Özel, kanıta dayalı raporlama</strong>
          <p>
            {user.role === "TECHNICIAN"
              ? "Yalnızca kendi raporunuzu görebilirsiniz."
              : "Yalnızca yetkili raporlama kapsamınızdaki teknisyenleri görebilirsiniz."}{" "}
            Genel performans puanı, ücret önerisi veya disiplin kararı üretilmez.
          </p>
        </div>
        <span>SENTETİK VERİ</span>
      </section>
      <ErrorMessage message={error} />
      {notice && (
        <div role="status" className="notice">
          {notice}
        </div>
      )}
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>Raporlama kapsamı</h2>
            <p>
              Göstergeler yalnızca yönetici tarafından doğrulanmış ziyaretleri içerir. Dönem sınırları UTC doğrulama zamanına göredir; bitiş tarihi dahil değildir.
            </p>
          </div>
          <FileCheck2 size={22} />
        </div>
        <form className="report-controls" onSubmit={generate}>
          <Field name="Teknisyen">
            <select
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
              disabled={user.role === "TECHNICIAN" || !subjects.length}
            >
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </Field>
          <Field name="Dönem başlangıcı (UTC)">
            <input
              type="date"
              required
              value={period.start}
              onChange={(e) => setPeriod({ ...period, start: e.target.value })}
            />
          </Field>
          <Field name="Dönem bitişi, dahil değil (UTC)">
            <input
              type="date"
              required
              value={period.end}
              onChange={(e) => setPeriod({ ...period, end: e.target.value })}
            />
          </Field>
          <Field name="Formül sürümü">
            <select
              value={version}
              onChange={(e) => setVersion(e.target.value)}
            >
              {versions.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </Field>
          <button
            className="primary"
            disabled={busy || loading || !selected || loadedScope !== scopeKey}
          >
            {busy ? "Hazırlanıyor…" : "Rapor anlık görüntüsü oluştur"}
            <RefreshCw size={15} />
          </button>
        </form>
      </section>
      {loading && (
        <section className="panel empty" role="status">
          Yetkili olduğunuz rapor geçmişi yükleniyor…
        </section>
      )}
      {!loading && !error && !subjects.length && (
        <section className="panel empty">
          <ShieldCheck />
          <h2>Rapor erişimi tanımlanmamış</h2>
          <p>
            {user.role === "ADMINISTRATOR"
              ? "Yönetici rolü özel raporlara otomatik erişim sağlamaz. İlgili teknisyen için açık erişim izni gerekir."
              : "Raporlama kapsamınıza teknisyen ekibi atanmamış. Yetkili erişim yöneticisine başvurun."}
          </p>
        </section>
      )}
      {!loading && !error && selected && !snapshot && (
        <section className="panel empty">
          <FileCheck2 />
          <h2>Bu dönem için rapor anlık görüntüsü yok</h2>
          <p>
            Tekrarlanabilir bir rapor anlık görüntüsü oluşturun. Yetersiz veya eksik kanıtlar “Hesaplanamadı” olarak gösterilir.
          </p>
        </section>
      )}
      {snapshot && (
        <>
          <section className="report-heading">
            <div>
              <span className="eyebrow">DOĞRULANMIŞ SERVİS KANITLARI</span>
              <h2>{subject?.name} · Teknisyen analizi</h2>
              <p>
                {date(snapshot.period_start)} →{" "}
                {date(snapshot.period_end)} dahil değil ·{" "}
                {snapshot.formula_version} · Revizyon {snapshot.revision}
              </p>
            </div>
            <div className="button-row">
              <button
                className="secondary"
                disabled={busy || !snapshot.permissions.export}
                onClick={() => download("csv")}
              >
                <ArrowDownToLine size={15} />
                CSV dışa aktar
              </button>
              <button
                className="secondary"
                disabled={busy || !snapshot.permissions.export}
                onClick={() => download("json")}
              >
                JSON dışa aktar
              </button>
            </div>
          </section>
          <div className="metric-grid">
            {metrics.map((m) => (
              <button
                className="metric-card"
                key={m.key}
                onClick={() => setMetric(m)}
              >
                <div className="metric-title">
                  {text(m.title)}
                  <Info size={15} />
                </div>
                <strong>{displayMetric(m)}</strong>
                <div className="metric-ratio">{metricBasis(m)}</div>
                <span className={`metric-status ${m.status.toLowerCase()}`}>
                  {label(m.status)}
                </span>
                <small>{metricSupport(m)}</small>
              </button>
            ))}
          </div>
          <div className="report-detail-grid">
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Belgelenmiş göstergeler</h2>
                  <p>
                    Paydaları açıklanmış gözlenen oranlar. Eksik kanıtlar tahmini değerlerle doldurulmaz.
                  </p>
                </div>
              </div>
              <div className="indicator-chart">
                {metrics
                  .filter((m) => m.unit === "percent")
                  .map((m) => (
                    <div key={m.key} className="indicator-row">
                      <div>
                        <span>{text(m.title)}</span>
                        <strong>{displayMetric(m)}</strong>
                      </div>
                      {m.value !== null ? (
                        <meter
                          min={0}
                          max={100}
                          value={m.value}
                          aria-label={`${text(m.title)}: ${number(m.numerator)} / ${number(m.denominator)}, ${percentage(m.value)}`}
                        />
                      ) : (
                        <div className="insufficient-bar">
                          {label(m.status)}
                        </div>
                      )}
                    </div>
                  ))}
              </div>
            </section>
            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Servis bağlamı</h2>
                  <p>
                    Sonuçlar, teknisyen yetkinliğine ilişkin nedensel bir değerlendirme değildir.
                  </p>
                </div>
              </div>
              <div className="report-context">
                <p>
                  Çözülemeyen işler; yedek parça, erişim, güvenlik koşulları ve işin karmaşıklığından kaynaklanabilir.
                </p>
                <h3>Kaydedilen çözülememe nedenleri</h3>
                {Object.entries(snapshot.report.context.unresolved_reasons).map(
                  ([reason, count]) => (
                    <div className="context-count" key={reason}>
                      <span>{label(reason)}</span>
                      <strong>{number(Number(count))}</strong>
                    </div>
                  ),
                )}
                {!Object.keys(snapshot.report.context.unresolved_reasons)
                  .length && (
                  <p>Doğrulanmış kanıt kümesinde çözülememe nedeni yok.</p>
                )}
                <h3>Kaydedilen iş karmaşıklığı</h3>
                {Object.entries(snapshot.report.context.complexity).map(
                  ([level, count]) => (
                    <div className="context-count" key={level}>
                      <span>{label(level)}</span>
                      <strong>{number(Number(count))}</strong>
                    </div>
                  ),
                )}
              </div>
            </section>
          </div>
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Kanıt ve rapor geçmişi</h2>
                <p>
                  Anlık görüntü #{snapshot.id} ·{" "}
                  {number(snapshot.report.qualified_visit_ids.length)} uygun ziyaret · {number(snapshot.report.excluded_records.length)} kapsam dışı kayıt
                </p>
              </div>
              <History size={20} />
            </div>
            <div className="report-proof">
              <p className="break-text">
                Kanıt kümesi SHA-256 <code>{snapshot.evidence_hash}</code>
              </p>
              <p>
                Oluşturulma {formatTime(snapshot.created_at, timezone)} · Özel rapor okumaları ve dışa aktarmaları denetlenir.
              </p>
              <Field name="Geçmiş rapor anlık görüntüsü">
                <select
                  value={snapshot.id}
                  onChange={(e) => read(Number(e.target.value))}
                >
                  {snapshots.map((s) => (
                    <option key={s.id} value={s.id}>
                      {date(s.period_start)} →{" "}
                      {date(s.period_end)} · {s.formula_version} · Revizyon {s.revision} · #{s.id}
                    </option>
                  ))}
                </select>
              </Field>
              <div className="source-links">
                {snapshot.report.qualified_visit_ids.map((id: number) => (
                  <button
                    className="text-button"
                    key={id}
                    disabled={!snapshot.permissions.evidence || busy}
                    onClick={() => source(id)}
                  >
                    Ziyaret #{id}
                    <ArrowRight size={13} />
                  </button>
                ))}
              </div>
              {!snapshot.permissions.evidence && (
                <p>Kanıt ayrıntıları için ayrı erişim izni gerekir.</p>
              )}
              {snapshot.report.excluded_records.map((r: Row) => (
                <span className="reason-code" key={r.visit_id}>
                  Ziyaret #{r.visit_id}: {label(r.reason)}
                </span>
              ))}
            </div>
          </section>
        </>
      )}
      {metric && (
        <Modal title={text(metric.title)} size="wide" close={() => setMetric(null)}>
          <div className="modal-body form-stack metric-detail-body">
            <div className="detail-title">
              <strong className="metric-value">{displayMetric(metric)}</strong>
              <Badge value={metric.status} />
            </div>
            <dl className="detail-grid">
              <dt>
                {metric.key === "customer_feedback"
                  ? "Toplam değerlendirme puanı"
                  : metric.key === "verified_visits"
                    ? "Doğrulanmış ziyaret sayısı"
                    : "Pay"}
              </dt>
              <dd>{number(metric.numerator)}</dd>
              <dt>
                {metric.key === "customer_feedback"
                  ? "Kimliği doğrulanmış yanıtlar"
                  : metric.key === "verified_visits"
                    ? "Sayım normalizasyonu"
                    : "Payda"}
              </dt>
              <dd>
                {metric.key === "verified_visits"
                  ? `${number(metric.denominator)} (örneklem paydası değil)`
                  : number(metric.denominator)}
              </dd>
              <dt>Birim</dt>
              <dd>
                {metric.key === "customer_feedback"
                  ? "1–5 ölçeğinde ortalama değerlendirme"
                  : label(metric.unit)}
              </dd>
              <dt>Formül sürümü</dt>
              <dd>{metric.formula_version}</dd>
              <dt>Asgari kanıt</dt>
              <dd>
                {number(metric.minimum_evidence)}{" "}
                {metric.key === "customer_feedback"
                  ? "kimliği doğrulanmış yanıt"
                  : "destekleyici ziyaret"}
              </dd>
              <dt>Eksik veri durumu</dt>
              <dd>{label(metric.missing_data_status)}</dd>
            </dl>
            <h3>Hesaplama formülü</h3>
            <p className="formula-text">{text(metric.formula)}</p>
            {metric.value === null && (
              <div className="template-note">
                Hesaplanamadı — {label(metric.status)}. Kanıtla desteklenmeyen puan kullanılmaz.
              </div>
            )}
            <h3>Kaynak kayıtlar</h3>
            <div className="source-links">
              {metric.source_visit_ids.map((id: number) => (
                <button
                  key={id}
                  className="secondary"
                  disabled={!snapshot?.permissions.evidence || busy}
                  onClick={() => source(id)}
                >
                  Ziyaret #{id}
                </button>
              ))}
            </div>
            <p className="help break-text">
              Servis olayı kimlikleri:{" "}
              {metric.source_service_event_ids.join(", ") || "Yok"} · Geri bildirim kimlikleri: {metric.source_feedback_ids.join(", ") || "Yok"}
            </p>
            <h3>Kapsam dışı kayıtlar ve nedenleri</h3>
            {metric.excluded_records.map((r: Row, i: number) => (
              <p key={i} className="help">
                Ziyaret #{r.visit_id} · {label(r.reason)}
              </p>
            ))}
            {!metric.excluded_records.length && (
              <p className="help">Bu gösterge için kapsam dışı kayıt yok.</p>
            )}
            <p className="help">{text(metric.context.interpretation)}</p>
          </div>
        </Modal>
      )}
      {evidence && (
        <Modal
          title={`Dondurulmuş kanıt · Ziyaret #${evidence.visit_id}`}
          size="wide"
          description={`${evidence.work_order_reference} · ${snapshot?.formula_version}`}
          close={() => setEvidence(null)}
        >
          <div className="modal-body form-stack report-evidence-body">
            <div className="template-note">
              {evidence.work_order_reference} · {evidence.machine}
              <span>
                {evidence.provenance === "IMMUTABLE_VERIFICATION_EVIDENCE"
                  ? "Doğrulama kanıtı"
                  : "Eski kayıt kaynak bağlamı"}
              </span>
            </div>
            <dl className="detail-grid">
              <dt>Sonuç</dt>
              <dd>{label(evidence.outcome || "MISSING")}</dd>
              <dt>Doğrulandı</dt>
              <dd>
                {formatTime(evidence.verified_at, evidence.site_timezone)}
              </dd>
              <dt>Doğrulayan</dt>
              <dd>
                Kullanıcı #{evidence.verifier_id} · {label(evidence.verifier_role)}
              </dd>
              <dt>Gönderim olayı</dt>
              <dd>#{evidence.submitted_event_id || "Eksik"}</dd>
              <dt>Doğrulama olayı</dt>
              <dd>#{evidence.verification_event_id}</dd>
              <dt>Varış kanıtı</dt>
              <dd>
                {evidence.arrival_event_id
                  ? `Olay #${evidence.arrival_event_id} · ${formatTime(evidence.arrival_at, evidence.site_timezone)}`
                  : "Eksik — varış paydasına dahil değil"}
              </dd>
              <dt>Karmaşıklık</dt>
              <dd>{label(evidence.complexity || "UNKNOWN")}</dd>
            </dl>
            <h3>Doğrulanmış servis notları</h3>
            <p className="evidence-prose">
              {evidence.notes || "Gönderim kanıtı eksik."}
            </p>
            <h3>Tanı kanıtı ve bağlamı</h3>
            <p className="evidence-prose">
              {evidence.diagnostic_evidence || "Belirtilmedi."}
            </p>
            {evidence.unresolved_reason && (
              <span className="reason-code">{label(evidence.unresolved_reason)}</span>
            )}
            <h3>Kaydedilen kontrol listesi</h3>
            {Object.entries(evidence.checklist_results || {}).map(
              ([key, value]) => (
                <div className="context-count" key={key}>
                  <span>{text(key)}</span>
                  <strong>{value ? "Başarılı" : "Başarısız"}</strong>
                </div>
              ),
            )}
            <p className="help break-text">
              Değiştirilemez rapor anlık görüntüsü #{evidence.snapshot_id} ·{" "}
              {evidence.evidence_hash}
            </p>
          </div>
        </Modal>
      )}
    </div>
  );
}
