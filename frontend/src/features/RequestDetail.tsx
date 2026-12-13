import { useEffect, useState, type FormEvent } from "react";
import { api, send, sendVersioned, label, type Row, type TemplateField } from "../api";
import { Badge, ErrorMessage, Field, Modal, priorities } from "../components";
import { ArrowRight, Check, ChevronRight, Layers3, Plus } from "lucide-react";
import { formatTime } from "./fieldTime";
export default function RequestDetail({
  id,
  canReview,
  refresh,
  onOpenOrder,
}: {
  id: number;
  canReview: boolean;
  refresh: (s: string) => void;
  onOpenOrder?: (id: number) => void;
}) {
  const [detail, setDetail] = useState<Row | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [version, setVersion] = useState(0);
  const [timeline, setTimeline] = useState<Row | null>(null);
  useEffect(() => {
    let active = true;
    api(`/requests/${id}`)
      .then((d) => {
        if (active) {
          setDetail(d);
          if (d.work_order)
            api(`/work-order-timeline/${d.work_order.id}`)
              .then((value) => {
                if (active) setTimeline(value);
              })
              .catch((e) => {
                if (active) setError(e.message);
              });
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [id, version]);
  async function submit(e: FormEvent<HTMLFormElement>, isOrder: boolean) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const values = Object.fromEntries(new FormData(e.currentTarget));
    try {
      await api(
        isOrder
          ? `/work-orders/${detail!.work_order.id}`
          : `/requests/${id}/review`,
        isOrder ? sendVersioned("PATCH", values, detail!.work_order.version) : send("POST", values),
      );
      setVersion((v) => v + 1);
      refresh(isOrder ? "Work order status updated." : "Review recorded.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="modal-body request-detail">
      <ErrorMessage message={error} />
      {!detail ? (
        <p>Loading request…</p>
      ) : (
        <>
          <div className="request-context">
            <div className="detail-title">
              <span className="eyebrow">{detail.reference}</span>
              <Badge value={detail.status} />
            </div>
            <h2>{detail.summary}</h2>
            <p className="description">{detail.description}</p>
            <dl className="detail-grid">
              <dt>Customer</dt>
              <dd>{detail.customer}</dd>
              <dt>Machine / site</dt>
              <dd>
                {detail.machine} · {detail.site}
              </dd>
              <dt>Customer urgency</dt>
              <dd>{label(detail.customer_urgency)}</dd>
              <dt>Manager priority</dt>
              <dd>
                {detail.manager_priority
                  ? label(detail.manager_priority)
                  : "Not yet assigned"}
              </dd>
              <dt>Submitted</dt>
              <dd>{formatTime(detail.created_at, detail.site_timezone)}</dd>
              <dt>Template</dt>
              <dd>
                {detail.template_snapshot.name} · v
                {detail.template_snapshot.version}
              </dd>
            </dl>
            <h3>Submitted assessment</h3>
            <dl className="detail-grid">
              {detail.template_snapshot.fields.map((f: TemplateField) => (
                <div className="dl-row" key={f.key}>
                  <dt>{f.label}</dt>
                  <dd>
                    {typeof detail.answers[f.key] === "boolean"
                      ? detail.answers[f.key]
                        ? "Yes"
                        : "No"
                      : (detail.answers[f.key] ?? "Not supplied")}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="work-order-context">
            {detail.review_note && (
              <div className="template-note">
                Review note: {detail.review_note}
              </div>
            )}
            {canReview && detail.status === "SUBMITTED" && (
              <form
                className="review-form form-stack"
                onSubmit={(e) => submit(e, false)}
              >
                <h3>Manager review</h3>
                <div className="form-row">
                  <Field name="Decision">
                    <select name="decision">
                      <option value="ACCEPT">Accept & create work order</option>
                      <option value="REJECT">Reject request</option>
                    </select>
                  </Field>
                  <Field name="Manager priority">
                    <select name="manager_priority" defaultValue="NORMAL">
                      {priorities.map((p) => (
                        <option key={p}>{p}</option>
                      ))}
                    </select>
                  </Field>
                </div>
                <Field name="Review reason">
                  <textarea
                    name="note"
                    required
                    minLength={5}
                    maxLength={2000}
                    rows={2}
                  />
                </Field>
                <button disabled={busy} className="primary">
                  {busy ? "Recording…" : "Record review"}
                  <Check size={16} />
                </button>
              </form>
            )}
            {detail.work_order && (
              <section className="review-form">
                <div className="detail-title">
                  <h3>{detail.work_order.reference}</h3>
                  <Badge value={detail.work_order.status} />
                </div>
                <p className="help">
                  Planning, dispatch, and service activity are available in the
                  field service workspace.
                </p>
                {canReview &&
                  ["OPEN", "ON_HOLD"].includes(detail.work_order.status) && (
                    <form
                      className="form-stack"
                      onSubmit={(e) => submit(e, true)}
                    >
                      <p className="help">
                        Current state: {label(detail.work_order.status)}. A
                        transition is applied only after you select a new status
                        and submit a reason.
                      </p>
                      <Field name="New work order status">
                        <select name="status" required defaultValue="">
                          <option value="" disabled>
                            Choose a new status
                          </option>
                          {(detail.work_order.status === "OPEN"
                            ? ["ON_HOLD", "CANCELLED"]
                            : ["OPEN", "CANCELLED"]
                          ).map((s) => (
                            <option key={s} value={s}>
                              {label(s)}
                            </option>
                          ))}
                        </select>
                      </Field>
                      <Field name="Status change reason">
                        <input
                          name="note"
                          required
                          minLength={5}
                          maxLength={2000}
                        />
                      </Field>
                      <button className="secondary" disabled={busy}>
                        Update work order
                      </button>
                    </form>
                  )}
              </section>
            )}
            {detail.work_order && onOpenOrder && canReview && (
              <button
                className="secondary full"
                onClick={() => onOpenOrder(detail.work_order.id)}
              >
                Open this work order in field service
                <ArrowRight size={16} />
              </button>
            )}
            {timeline && (
              <section className="linked-appointments">
                <h3>Linked bookings & service visits</h3>
                {timeline.appointments.map((a: Row) => (
                  <article className="linked-appointment" key={a.booking_id}>
                    <div>
                      <strong>
                        Booking #{a.booking_id} · Visit #{a.visit_id}
                      </strong>
                      <Badge value={a.visit_status || a.booking_status} />
                    </div>
                    <p>
                      {a.technician} ·{" "}
                      {formatTime(a.starts_at, detail.site_timezone)} →{" "}
                      {formatTime(a.ends_at, detail.site_timezone)}
                    </p>
                    {a.outcome && (
                      <span className="help">
                        Manager-verified outcome: {label(a.outcome)}
                      </span>
                    )}
                  </article>
                ))}
                {!timeline.appointments.length && (
                  <p className="help">
                    No confirmed appointment yet. Planning and eligibility must
                    be validated first.
                  </p>
                )}
              </section>
            )}
          </div>
          <section className="request-audit">
            <h3 className="audit-heading">Activity & audit trail</h3>
            <ol className="timeline">
              {detail.audit.map((a: Row) => (
                <li key={a.id}>
                  <span className="timeline-dot" />
                  <strong>{label(a.action)}</strong>
                  <small>
                    {a.actor} · {new Date(a.created_at).toLocaleString("en-GB")}
                  </small>
                  {a.details.note && <p>{a.details.note}</p>}
                  {a.details.from && (
                    <span>
                      {label(a.details.from)} → {label(a.details.to)}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          </section>
        </>
      )}
    </div>
  );
}
