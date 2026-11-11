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
  return metric.value === null
    ? "N/A"
    : `${Number.isInteger(metric.value) ? metric.value : metric.value.toFixed(2)}${metric.unit === "percent" ? "%" : metric.unit === "rating / 5" ? " / 5" : ""}`;
}
// Presentation only: calculations and immutable backend snapshots are unchanged.
export function metricBasis(metric: Row) {
  const n = metric.numerator,
    d = metric.denominator;
  switch (metric.key) {
    case "verified_visits":
      return `${n} manager-verified visit${n === 1 ? "" : "s"}`;
    case "customer_feedback":
      return `${d} authenticated customer response${d === 1 ? "" : "s"} · ${n} total rating points`;
    case "resolution_rate":
      return `${n} supported resolutions from ${d} documented outcomes`;
    case "appointment_adherence":
      return `${n} within-window arrivals from ${d} evidenced visits`;
    case "documentation":
      return `${n} complete reports from ${d} verified visits`;
    case "procedure_compliance":
      return `${n} passed items from ${d} recorded checklist items`;
    default:
      return `${n} of ${d} eligible records`;
  }
}
export function metricSupport(metric: Row) {
  const unit = metric.key === "customer_feedback" ? "responses" : "visits";
  return `Evidence: ${metric.supporting_visit_count} ${unit} · Minimum ${metric.minimum_evidence}`;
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
          const sorted = list.sort((a, b) => a.name.localeCompare(b.name));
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
          ? "The existing snapshot was reused: evidence and formula are unchanged."
          : `Immutable report revision ${value.revision} created from verified evidence.`,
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
        "Historical snapshot loaded. Its evidence has not been recomputed.",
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
        const failure = await response.json();
        throw new Error(failure.detail || "Export permission denied.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `technician-report-${snapshot!.id}.${format}`;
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
          <strong>Private, evidence-based reporting</strong>
          <p>
            {user.role === "TECHNICIAN"
              ? "Only your own report is available."
              : "Only technicians in your authorized reporting scope are available."}{" "}
            No overall performance score, pay recommendation, or disciplinary
            decision is generated.
          </p>
        </div>
        <span>SYNTHETIC DATA</span>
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
            <h2>Reporting scope</h2>
            <p>
              Indicators include only manager-verified visits. Period boundaries
              use UTC verification timestamps; the end date is exclusive.
            </p>
          </div>
          <FileCheck2 size={22} />
        </div>
        <form className="report-controls" onSubmit={generate}>
          <Field name="Technician">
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
          <Field name="Period start (UTC)">
            <input
              type="date"
              required
              value={period.start}
              onChange={(e) => setPeriod({ ...period, start: e.target.value })}
            />
          </Field>
          <Field name="Period end, exclusive (UTC)">
            <input
              type="date"
              required
              value={period.end}
              onChange={(e) => setPeriod({ ...period, end: e.target.value })}
            />
          </Field>
          <Field name="Formula version">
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
            {busy ? "Preparing…" : "Generate snapshot"}
            <RefreshCw size={15} />
          </button>
        </form>
      </section>
      {loading && (
        <section className="panel empty" role="status">
          Loading your authorized report history…
        </section>
      )}
      {!loading && !subjects.length && (
        <section className="panel empty">
          <ShieldCheck />
          <h2>No reporting access assigned</h2>
          <p>
            {user.role === "ADMINISTRATOR"
              ? "Administrator role does not grant private report access. An explicit subject grant is required."
              : "No technician team has been assigned to your reporting scope. Contact an authorized access administrator."}
          </p>
        </section>
      )}
      {!loading && selected && !snapshot && (
        <section className="panel empty">
          <FileCheck2 />
          <h2>No snapshot for this period</h2>
          <p>
            Generate a deterministic snapshot. Insufficient or missing evidence
            is displayed as N/A.
          </p>
        </section>
      )}
      {snapshot && (
        <>
          <section className="report-heading">
            <div>
              <span className="eyebrow">VERIFIED SERVICE EVIDENCE</span>
              <h2>{subject?.name} · Technician analytics</h2>
              <p>
                {snapshot.period_start.slice(0, 10)} →{" "}
                {snapshot.period_end.slice(0, 10)} exclusive ·{" "}
                {snapshot.formula_version} · Revision {snapshot.revision}
              </p>
            </div>
            <div className="button-row">
              <button
                className="secondary"
                disabled={busy || !snapshot.permissions.export}
                onClick={() => download("csv")}
              >
                <ArrowDownToLine size={15} />
                Export CSV
              </button>
              <button
                className="secondary"
                disabled={busy || !snapshot.permissions.export}
                onClick={() => download("json")}
              >
                Export JSON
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
                  {m.title}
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
                  <h2>Documented indicators</h2>
                  <p>
                    Observed proportions with published denominators. Missing
                    evidence is never imputed.
                  </p>
                </div>
              </div>
              <div className="indicator-chart">
                {metrics
                  .filter((m) => m.unit === "percent")
                  .map((m) => (
                    <div key={m.key} className="indicator-row">
                      <div>
                        <span>{m.title}</span>
                        <strong>{displayMetric(m)}</strong>
                      </div>
                      {m.value !== null ? (
                        <meter
                          min={0}
                          max={100}
                          value={m.value}
                          aria-label={`${m.title}: ${m.numerator} of ${m.denominator}, ${m.value} percent`}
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
                  <h2>Service context</h2>
                  <p>
                    Outcomes are not a causal assessment of technician ability.
                  </p>
                </div>
              </div>
              <div className="report-context">
                <p>
                  Unresolved work can reflect spare parts, access, safety
                  conditions, and case complexity.
                </p>
                <h3>Recorded unresolved reasons</h3>
                {Object.entries(snapshot.report.context.unresolved_reasons).map(
                  ([reason, count]) => (
                    <div className="context-count" key={reason}>
                      <span>{label(reason)}</span>
                      <strong>{String(count)}</strong>
                    </div>
                  ),
                )}
                {!Object.keys(snapshot.report.context.unresolved_reasons)
                  .length && (
                  <p>No unresolved reasons in the verified evidence set.</p>
                )}
                <h3>Recorded case complexity</h3>
                {Object.entries(snapshot.report.context.complexity).map(
                  ([level, count]) => (
                    <div className="context-count" key={level}>
                      <span>{label(level)}</span>
                      <strong>{String(count)}</strong>
                    </div>
                  ),
                )}
              </div>
            </section>
          </div>
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Evidence & report history</h2>
                <p>
                  Snapshot #{snapshot.id} ·{" "}
                  {snapshot.report.qualified_visit_ids.length} qualified visits
                  · {snapshot.report.excluded_records.length} excluded records
                </p>
              </div>
              <History size={20} />
            </div>
            <div className="report-proof">
              <p className="break-text">
                Evidence-set SHA-256 <code>{snapshot.evidence_hash}</code>
              </p>
              <p>
                Created {formatTime(snapshot.created_at, timezone)} · Reading
                and exporting private reports is audited.
              </p>
              <Field name="Historical snapshot">
                <select
                  value={snapshot.id}
                  onChange={(e) => read(Number(e.target.value))}
                >
                  {snapshots.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.period_start.slice(0, 10)} →{" "}
                      {s.period_end.slice(0, 10)} · {s.formula_version} ·
                      Revision {s.revision} · #{s.id}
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
                    Visit #{id}
                    <ArrowRight size={13} />
                  </button>
                ))}
              </div>
              {!snapshot.permissions.evidence && (
                <p>Evidence details require a separate permission.</p>
              )}
              {snapshot.report.excluded_records.map((r: Row) => (
                <span className="reason-code" key={r.visit_id}>
                  Visit #{r.visit_id}: {r.reason}
                </span>
              ))}
            </div>
          </section>
        </>
      )}
      {metric && (
        <Modal title={metric.title} size="wide" close={() => setMetric(null)}>
          <div className="modal-body form-stack metric-detail-body">
            <div className="detail-title">
              <strong className="metric-value">{displayMetric(metric)}</strong>
              <Badge value={metric.status} />
            </div>
            <dl className="detail-grid">
              <dt>
                {metric.key === "customer_feedback"
                  ? "Total rating points"
                  : metric.key === "verified_visits"
                    ? "Verified visit count"
                    : "Numerator"}
              </dt>
              <dd>{metric.numerator}</dd>
              <dt>
                {metric.key === "customer_feedback"
                  ? "Authenticated responses"
                  : metric.key === "verified_visits"
                    ? "Count normalization"
                    : "Denominator"}
              </dt>
              <dd>
                {metric.key === "verified_visits"
                  ? `${metric.denominator} (not a sample denominator)`
                  : metric.denominator}
              </dd>
              <dt>Unit</dt>
              <dd>
                {metric.key === "customer_feedback"
                  ? "Average rating on a 1–5 scale"
                  : metric.unit}
              </dd>
              <dt>Formula version</dt>
              <dd>{metric.formula_version}</dd>
              <dt>Minimum evidence</dt>
              <dd>
                {metric.minimum_evidence}{" "}
                {metric.key === "customer_feedback"
                  ? "authenticated responses"
                  : "supporting visits"}
              </dd>
              <dt>Missing data status</dt>
              <dd>{label(metric.missing_data_status)}</dd>
            </dl>
            <h3>Calculation formula</h3>
            <p className="formula-text">{metric.formula}</p>
            {metric.value === null && (
              <div className="template-note">
                N/A — {label(metric.status)}. No unsupported score is
                substituted.
              </div>
            )}
            <h3>Source records</h3>
            <div className="source-links">
              {metric.source_visit_ids.map((id: number) => (
                <button
                  key={id}
                  className="secondary"
                  disabled={!snapshot?.permissions.evidence || busy}
                  onClick={() => source(id)}
                >
                  Visit #{id}
                </button>
              ))}
            </div>
            <p className="help break-text">
              ServiceEvent ids:{" "}
              {metric.source_service_event_ids.join(", ") || "None"} · Feedback
              ids: {metric.source_feedback_ids.join(", ") || "None"}
            </p>
            <h3>Excluded records & reasons</h3>
            {metric.excluded_records.map((r: Row, i: number) => (
              <p key={i} className="help">
                Visit #{r.visit_id} · {r.reason}
              </p>
            ))}
            {!metric.excluded_records.length && (
              <p className="help">No excluded records for this indicator.</p>
            )}
            <p className="help">{metric.context.interpretation}</p>
          </div>
        </Modal>
      )}
      {evidence && (
        <Modal
          title={`Frozen evidence · Visit #${evidence.visit_id}`}
          size="wide"
          description={`${evidence.work_order_reference} · ${snapshot?.formula_version}`}
          close={() => setEvidence(null)}
        >
          <div className="modal-body form-stack report-evidence-body">
            <div className="template-note">
              {evidence.work_order_reference} · {evidence.machine}
              <span>
                {evidence.provenance === "IMMUTABLE_VERIFICATION_EVIDENCE"
                  ? "Verification evidence"
                  : "Legacy source context"}
              </span>
            </div>
            <dl className="detail-grid">
              <dt>Outcome</dt>
              <dd>{label(evidence.outcome || "MISSING")}</dd>
              <dt>Verified</dt>
              <dd>
                {formatTime(evidence.verified_at, evidence.site_timezone)}
              </dd>
              <dt>Verifier</dt>
              <dd>
                User #{evidence.verifier_id} · {label(evidence.verifier_role)}
              </dd>
              <dt>Submission event</dt>
              <dd>#{evidence.submitted_event_id || "Missing"}</dd>
              <dt>Verification event</dt>
              <dd>#{evidence.verification_event_id}</dd>
              <dt>Arrival evidence</dt>
              <dd>
                {evidence.arrival_event_id
                  ? `Event #${evidence.arrival_event_id} · ${formatTime(evidence.arrival_at, evidence.site_timezone)}`
                  : "Missing — excluded from arrival denominator"}
              </dd>
              <dt>Complexity</dt>
              <dd>{label(evidence.complexity || "UNKNOWN")}</dd>
            </dl>
            <h3>Verified service notes</h3>
            <p className="evidence-prose">
              {evidence.notes || "Missing submission evidence."}
            </p>
            <h3>Diagnostic evidence & context</h3>
            <p className="evidence-prose">
              {evidence.diagnostic_evidence || "Not supplied."}
            </p>
            {evidence.unresolved_reason && (
              <span className="reason-code">{evidence.unresolved_reason}</span>
            )}
            <h3>Recorded checklist</h3>
            {Object.entries(evidence.checklist_results || {}).map(
              ([key, value]) => (
                <div className="context-count" key={key}>
                  <span>{key}</span>
                  <strong>{value ? "Passed" : "Not passed"}</strong>
                </div>
              ),
            )}
            <p className="help break-text">
              Immutable report snapshot #{evidence.snapshot_id} ·{" "}
              {evidence.evidence_hash}
            </p>
          </div>
        </Modal>
      )}
    </div>
  );
}
