import { useState, type FormEvent } from "react";
import { ArrowRight, Check, Plus, ShieldCheck } from "lucide-react";
import { api, send, label, type Row } from "../api";
import { Badge, ErrorMessage, Field } from "../components";
import { formatTime, localValue, zonedISO } from "./fieldTime";
export default function RunDetail({
  run,
  data,
  onOverride,
}: {
  run: Row;
  data: Row;
  onOverride: (id: number, note: string) => Promise<void>;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [override, setOverride] = useState<number | null>(null),
    [offset, setOffset] = useState(0),
    [filter, setFilter] = useState("SUMMARY");
  const grouped = new Map<string, Row[]>();
  for (const candidate of run.candidates) {
    const key = `${candidate.work_order_id}-${candidate.technician_id}`;
    grouped.set(key, [...(grouped.get(key) || []), candidate]);
  }
  const summary = [...grouped.values()].map(
    (items) => items.find((c) => c.selected) || items[0],
  );
  const candidates: Row[] =
    filter === "SUMMARY"
      ? summary
      : run.candidates.filter(
          (c: Row) =>
            filter === "ALL" ||
            (filter === "EXCLUDED" ? !c.eligible : c.selected),
        );
  const cp = run.comparisons.B4_CP_SAT;
  return (
    <div className="modal-body form-stack">
      <div className="detail-title">
        <Badge value={run.solver_status} />
        <span className="help">Selected method: {label(run.method)}</span>
        <span className="help">{run.policy_version}</span>
      </div>
      <p className="help">
        {cp.global_lexicographic_optimum
          ? "CP-SAT comparison: all lexicographic stages are proven optimal over the enumerated candidate slots."
          : "A global lexicographic optimum was not proven. A safe deterministic baseline is used when CP-SAT does not prove all stages."}{" "}
        Solver stages: {run.stage_statuses.join(" → ")}.
      </p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>METHOD</th>
              <th>ASSIGNED</th>
              <th>WEIGHTED COVERAGE</th>
              <th>EST. TRAVEL + WORKLOAD</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(run.comparisons).map(([method, raw]) => {
              const metric = raw as Row;
              return (
                <tr key={method}>
                  <td>{label(method)}</td>
                  <td>{metric.assigned_count}</td>
                  <td>{metric.priority_weighted_coverage}</td>
                  <td>{metric.estimated_travel_workload_cost} min</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="help break-text">
        Input SHA-256: {run.input_hash}. Matrix:{" "}
        {run.input_snapshot.tables.travel_matrices.at(-1)?.version || "Missing"}
        .
      </p>
      <Field name="Candidate view">
        <select
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setOffset(0);
          }}
        >
          <option value="SUMMARY">One result per technician and order</option>
          <option value="ALL">All candidate records</option>
          <option value="SELECTED">Selected proposals</option>
          <option value="EXCLUDED">Excluded technicians</option>
        </select>
      </Field>
      <div className="candidate-list">
        {candidates.slice(offset, offset + 20).map((c) => {
          const order = data.orders.find((o: Row) => o.id === c.work_order_id),
            tech = data.technicians.find((t: Row) => t.id === c.technician_id);
          return (
            <article className="candidate" key={c.id}>
              <div className="detail-title">
                <strong>{tech?.name || `Technician ${c.technician_id}`}</strong>
                <Badge
                  value={
                    c.booking_reason === "BOOKED"
                      ? "CONFIRMED"
                      : c.eligible
                        ? "ELIGIBLE"
                        : "EXCLUDED"
                  }
                />
              </div>
              <p>
                {order?.reference} ·{" "}
                {formatTime(c.starts_at, order?.site.timezone)}
                {c.ends_at &&
                  ` → ${formatTime(c.ends_at, order?.site.timezone)}`}
              </p>
              {c.eligible && (
                <small>
                  Estimated travel: {c.estimated_travel_minutes} min · Existing
                  daily service workload: {c.workload_minutes} min
                  {c.selected ? " · Selected proposal" : ""}
                </small>
              )}
              {c.exclusion_reasons.map((r: string) => (
                <span className="reason-code" key={r}>
                  {r === 'HOLIDAY_WORK_NOT_AUTHORIZED' ? 'Tatil tarihinde çalışma onayı yok.' : r}
                </span>
              ))}
              {c.booking_reason && c.booking_reason !== "BOOKED" && (
                <span className="reason-code">{c.booking_reason}</span>
              )}
              {c.eligible && !c.booking_reason && (
                <button
                  className="text-button"
                  onClick={() => setOverride(c.id)}
                >
                  Select with manager reason
                </button>
              )}
            </article>
          );
        })}
      </div>
      <div className="pagination">
        <button
          className="secondary"
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - 20))}
        >
          Previous
        </button>
        <small>
          {candidates.length
            ? `${offset + 1}–${Math.min(offset + 20, candidates.length)} of ${candidates.length}`
            : "No candidates"}
        </small>
        <button
          className="secondary"
          disabled={offset + 20 >= candidates.length}
          onClick={() => setOffset(offset + 20)}
        >
          Next
        </button>
      </div>
      <h3>Committed booking results</h3>
      {run.bookings.map((b: Row) => (
        <p key={b.id}>
          Booking #{b.id} · <Badge value={b.status} /> · Work order #
          {b.work_order_id}
        </p>
      ))}
      {!run.bookings.length && (
        <p className="help">
          No booking was committed for this run. A proposal alone is not a
          reservation.
        </p>
      )}
      {override !== null && (
        <form
          className="form-stack review-form"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            const form = new FormData(e.currentTarget);
            try {
              await onOverride(override, String(form.get("note")));
              setOverride(null);
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <Field name="Manager selection reason">
            <textarea name="note" required minLength={10} maxLength={2000} />
          </Field>
          <p className="help">
            The same current-state booking validator applies. Stale evidence and
            hard-constraint violations cannot be overridden.
          </p>
          <ErrorMessage message={error} />
          <button className="primary" disabled={busy}>
            Validate & book selection
          </button>
        </form>
      )}
    </div>
  );
}
