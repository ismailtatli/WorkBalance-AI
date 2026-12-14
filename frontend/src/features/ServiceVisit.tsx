import { useState, type FormEvent } from "react";
import { ArrowRight, Check, Plus, ShieldCheck } from "lucide-react";
import { api, sendVersioned, label, type Row } from "../api";
import { Badge, ErrorMessage, Field } from "../components";
import { calendarTime as formatTime, localValue, zonedISO } from "./fieldTime";
import Replanning from './Replanning';
import VisitAttachments from './VisitAttachments';
const unresolved = [
  "PARTS_REQUIRED",
  "SPECIALIST_REQUIRED",
  "ACCESS_BLOCKED",
  "FAULT_NOT_REPRODUCED",
  "SAFETY_CONCERN",
];
export default function VisitDetail({
  initial,
  staff,
  onChange,
  onFollowup,
}: {
  initial: Row;
  staff: boolean;
  onChange: (v: Row) => void;
  onFollowup: (id: number) => void;
}) {
  const visit = initial;
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [outcome, setOutcome] = useState(visit.outcome || "RESOLVED");
  async function post(path: string, body: Row) {
    setBusy(true);
    setError("");
    try {
      onChange(await api(`/visits/${visit.id}/${path}`, sendVersioned("POST", body, visit.version)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="modal-body form-stack visit-content">
      <div className="detail-title">
        <h2>
          {visit.machine} · {visit.work_order.reference}
        </h2>
        <Badge value={visit.status} />
      </div>
      <p>{visit.summary}</p>
      <dl className="detail-grid">
        <dt>Technician</dt>
        <dd>{visit.technician}</dd>
        <dt>Facility</dt>
        <dd>{visit.site}</dd>
        <dt>Appointment</dt>
        <dd>
          {formatTime(visit.booking.starts_at, visit.site_timezone)} →{" "}
          {formatTime(visit.booking.ends_at, visit.site_timezone)}
          <small className="cell-secondary">{visit.site_timezone}</small>
        </dd>
        <dt>Work order state</dt>
        <dd>
          <Badge value={visit.work_order.status} />
        </dd>
      </dl>
      <ErrorMessage message={error} />
      <VisitAttachments key={visit.id} visit={visit} onChange={onChange} onBusy={setBusy} disabled={busy} />
      {staff && visit.status === 'SCHEDULED' && visit.booking.status === 'CONFIRMED' && visit.work_order.status === 'SCHEDULED' &&
        <Replanning key={`${visit.id}-${visit.version}`} visit={visit} onChange={onChange} />}
      {!staff && ["SCHEDULED", "TRAVELING"].includes(visit.status) && (
        <button
          className="primary"
          disabled={busy}
          onClick={() =>
            post("transition", {
              status: visit.status === "SCHEDULED" ? "TRAVELING" : "ON_SITE",
            })
          }
        >
          {visit.status === "SCHEDULED" ? "Start travel" : "Arrive on site"}
          <ArrowRight size={15} />
        </button>
      )}
      {!staff && ["ON_SITE", "RETURNED"].includes(visit.status) && (
        <form
          className="form-stack review-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            post("transition", {
              status: "SUBMITTED",
              notes: f.get("notes"),
              outcome,
              checklist_results: Object.fromEntries(
                visit.work_order.checklist.map((c: string, i: number) => [
                  c,
                  f.get(`check_${i}`) === "true",
                ]),
              ),
              unresolved_reason:
                outcome === "UNRESOLVED" ? f.get("reason") : null,
              evidence: f.get("evidence") || null,
            });
          }}
        >
          <h3>Service report</h3>
          <Field name="Service notes">
            <textarea
              name="notes"
              required
              minLength={10}
              maxLength={5000}
              rows={3}
              defaultValue={visit.notes || ""}
            />
          </Field>
          <fieldset>
            <legend>Required service checklist</legend>
            {visit.work_order.checklist.map((item: string, i: number) => (
              <Field key={item} name={item}>
                <select
                  name={`check_${i}`}
                  required
                  defaultValue={
                    visit.checklist_results[item] === undefined
                      ? ""
                      : String(visit.checklist_results[item])
                  }
                >
                  <option value="">Select result</option>
                  <option value="true">Passed</option>
                  <option value="false">Not passed</option>
                </select>
              </Field>
            ))}
          </fieldset>
          <Field name="Service outcome">
            <select
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
            >
              <option value="RESOLVED">Resolved</option>
              <option value="UNRESOLVED">Unresolved — follow-up needed</option>
            </select>
          </Field>
          {outcome === "UNRESOLVED" && (
            <Field name="Unresolved reason">
              <select name="reason" required>
                <option value="">Select reason</option>
                {unresolved.map((r) => (
                  <option key={r} value={r}>
                    {label(r)}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field
            name={
              outcome === "UNRESOLVED"
                ? "Evidence (required for unresolved work)"
                : "Diagnostic evidence (optional)"
            }
          >
            <textarea
              name="evidence"
              required={outcome === "UNRESOLVED"}
              minLength={outcome === "UNRESOLVED" ? 10 : undefined}
              maxLength={5000}
              defaultValue={visit.evidence || ""}
            />
          </Field>
          <button className="primary" disabled={busy}>
            Submit for manager verification
            <Check size={15} />
          </button>
        </form>
      )}
      {visit.notes && (
        <section className="submitted-report">
          <h3>Submitted service report</h3>
          <p>{visit.notes}</p>
          <dl className="detail-grid">
            <dt>Outcome</dt>
            <dd>{visit.outcome && label(visit.outcome)}</dd>
            {visit.unresolved_reason && (
              <>
                <dt>Reason</dt>
                <dd>{label(visit.unresolved_reason)}</dd>
              </>
            )}
            {visit.evidence && (
              <>
                <dt>Evidence</dt>
                <dd>{visit.evidence}</dd>
              </>
            )}
            {Object.entries(visit.checklist_results).map(([key, value]) => (
              <div className="dl-row" key={key}>
                <dt>{key}</dt>
                <dd>{value ? "Passed" : "Not passed"}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      {staff && visit.status === "SUBMITTED" && (
        <form
          className="form-stack review-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            post("verify", {
              decision: f.get("decision"),
              note: f.get("note"),
            });
          }}
        >
          <h3>Manager verification</h3>
          <Field name="Verification decision">
            <select name="decision">
              <option value="VERIFY">Verify submitted outcome</option>
              <option value="RETURN">Return for correction</option>
            </select>
          </Field>
          <Field name="Verification reason">
            <textarea name="note" required minLength={10} maxLength={2000} />
          </Field>
          <button disabled={busy} className="primary">
            Record verification
            <ShieldCheck size={15} />
          </button>
        </form>
      )}
      {staff && visit.work_order.status === "FOLLOW_UP_REQUIRED" && (
        <button
          className="primary"
          onClick={() => onFollowup(visit.work_order.id)}
        >
          Plan follow-up under this work order
          <ArrowRight size={15} />
        </button>
      )}
      {staff &&
        ["SCHEDULED", "TRAVELING", "ON_SITE", "RETURNED"].includes(
          visit.status,
        ) && (
          <form
            className="form-stack review-form"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              post("cancel", { note: f.get("note") });
            }}
          >
            <Field name="Cancellation reason">
              <input name="note" required minLength={10} maxLength={2000} />
            </Field>
            <button className="secondary danger" disabled={busy}>
              Cancel booking & require follow-up
            </button>
          </form>
        )}
      <h3>Append-only service history</h3>
      <ol className="timeline">
        {visit.events.map((event: Row) => (
          <li key={event.id}>
            <span className="timeline-dot" />
            <strong>{event.action === 'EVIDENCE_ATTACHMENT_ADDED' ? 'Kanıt dosyası eklendi' : event.action === 'BOOKING_REPLACED' ? 'Rezervasyon değiştirildi' : event.action === "RESOURCE_FEASIBILITY_CHANGED" ? "Kaynak uygunluğu değişti" : label(event.action)}</strong>
            <small>
              {formatTime(event.created_at, visit.site_timezone)} · User #
              {event.actor_id}
            </small>
            {event.details.reason && <p>{event.details.reason}</p>}
          </li>
        ))}
      </ol>
    </div>
  );
}
