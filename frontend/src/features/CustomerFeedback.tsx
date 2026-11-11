import { useEffect, useState } from "react";
import { api, send, type Row } from "../api";
import { Field, ErrorMessage, Modal, Badge } from "../components";
export default function CustomerFeedback() {
  const [items, setItems] = useState<Row[]>([]),
    [error, setError] = useState(""),
    [selected, setSelected] = useState<Row | null>(null),
    [busy, setBusy] = useState(false),
    [loaded, setLoaded] = useState(false),
    [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    api<Row[]>("/customer/service-history")
      .then((data) => {
        if (active) setItems(data);
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, [revision]);
  return (
    <section className="panel customer-feedback">
      <div className="panel-heading">
        <div>
          <h2>Verified service & optional feedback</h2>
          <p>
            Only your organization’s manager-verified visits appear here.
            Feedback is optional and separate from private technician reporting.
          </p>
        </div>
      </div>
      <ErrorMessage message={error} />
      {!loaded && (
        <div className="empty" role="status">
          Loading verified service history…
        </div>
      )}
      {loaded && !items.length && (
        <div className="empty">
          No verified visits are ready for customer feedback.
        </div>
      )}
      {items.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>WORK ORDER</th>
                <th>MACHINE / SERVICE</th>
                <th>VERIFIED OUTCOME</th>
                <th>YOUR FEEDBACK</th>
              </tr>
            </thead>
            <tbody>
              {items.map((v) => (
                <tr key={v.visit_id}>
                  <td>{v.work_order_reference}</td>
                  <td>
                    {v.machine}
                    <span className="cell-secondary">{v.summary}</span>
                  </td>
                  <td>
                    <Badge value={v.outcome} />
                  </td>
                  <td>
                    {v.feedback ? (
                      `${v.feedback.rating} / 5 · Submitted`
                    ) : (
                      <button
                        className="text-button"
                        onClick={() => {
                          setSelected(v);
                          setError("");
                        }}
                      >
                        Provide optional feedback
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {selected && (
        <Modal
          title={`Customer feedback · ${selected.work_order_reference}`}
          close={() => setSelected(null)}
        >
          <form
            className="modal-body form-stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              setBusy(true);
              setError("");
              try {
                await api(
                  `/customer/visits/${selected.visit_id}/feedback`,
                  send("POST", {
                    rating: Number(form.get("rating")),
                    comment: String(form.get("comment") || "") || null,
                  }),
                );
                setSelected(null);
                setRevision((r) => r + 1);
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <p className="help">
              Authenticated feedback is optional. One submission per visit is
              retained as evidence and cannot be silently overwritten.
            </p>
            <Field name="Customer rating">
              <select name="rating" required>
                <option value="">Select a rating</option>
                {[1, 2, 3, 4, 5].map((v) => (
                  <option key={v} value={v}>
                    {v} / 5
                  </option>
                ))}
              </select>
            </Field>
            <Field name="Optional comment">
              <textarea name="comment" maxLength={1000} />
            </Field>
            <ErrorMessage message={error} />
            <button className="primary" disabled={busy}>
              Submit customer feedback
            </button>
          </form>
        </Modal>
      )}
    </section>
  );
}
