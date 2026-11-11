import { useEffect, useState, type FormEvent } from "react";
import { api, send, label, type Row, type TemplateField } from "../api";
import { Badge, ErrorMessage, Field, Modal, priorities } from "../components";
import { ArrowRight, Check, ChevronRight, Layers3, Plus } from "lucide-react";
export default function RequestForm({
  machines,
  initialMachineId,
  onSuccess,
}: {
  machines: Row[];
  initialMachineId?: number | null;
  onSuccess: () => void;
}) {
  const [machineId, setMachineId] = useState(String(initialMachineId || "")),
    [template, setTemplate] = useState<Row | null>(null),
    [answers, setAnswers] = useState<Row>({}),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [fetching, setFetching] = useState(false);
  useEffect(() => {
    setTemplate(null);
    setAnswers({});
    setError("");
    if (!machineId) return;
    let active = true;
    setFetching(true);
    api(`/machines/${machineId}/template`)
      .then((t) => {
        if (active) setTemplate(t);
      })
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setFetching(false);
      });
    return () => {
      active = false;
    };
  }, [machineId]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!template) return;
    setBusy(true);
    setError("");
    const values = Object.fromEntries(new FormData(e.currentTarget));
    try {
      await api(
        "/requests",
        send("POST", {
          machine_id: Number(machineId),
          template_id: template.id,
          summary: values.summary,
          description: values.description,
          customer_urgency: values.customer_urgency,
          answers,
        }),
      );
      onSuccess();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      className="modal-body form-stack service-request-form"
      onSubmit={submit}
    >
      <Field name="Installed machine">
        <select
          required
          value={machineId}
          onChange={(e) => setMachineId(e.target.value)}
        >
          <option value="">Select a machine</option>
          {machines
            .filter((m) => m.active)
            .map((m) => (
              <option value={m.id} key={m.id}>
                {m.asset_tag} · {m.model} · {m.customer}
              </option>
            ))}
        </select>
      </Field>
      {fetching && (
        <p role="status">Loading the current machine-specific template…</p>
      )}
      {template && (
        <>
          <div className="template-note">
            <Layers3 size={18} />
            {template.name}
            <span>Version {template.version}</span>
          </div>
          <Field name="Issue summary">
            <input
              name="summary"
              required
              minLength={5}
              maxLength={200}
              placeholder="e.g. Spindle vibration / E204"
            />
          </Field>
          <Field name="Description">
            <textarea
              name="description"
              required
              minLength={10}
              maxLength={5000}
              rows={3}
              placeholder="Describe the issue and its impact on operations."
            />
          </Field>
          <Field name="Customer urgency">
            <select name="customer_urgency" defaultValue="NORMAL">
              {priorities.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </Field>
          <p className="help">
            Your urgency describes business impact. The service manager sets the
            operational priority separately.
          </p>
          <fieldset className="request-assessment">
            <legend>Machine-specific assessment</legend>
            {template.fields.map((f: TemplateField) => (
              <Field key={f.key} name={`${f.label}${f.required ? " *" : ""}`}>
                {f.type === "boolean" || f.type === "select" ? (
                  <select
                    required={f.required}
                    value={
                      answers[f.key] === undefined ? "" : String(answers[f.key])
                    }
                    onChange={(e) =>
                      setAnswers({
                        ...answers,
                        [f.key]:
                          f.type === "boolean"
                            ? e.target.value === ""
                              ? undefined
                              : e.target.value === "true"
                            : e.target.value,
                      })
                    }
                  >
                    <option value="">Select an answer</option>
                    {(f.type === "boolean" ? ["true", "false"] : f.options).map(
                      (o) => (
                        <option key={o} value={o}>
                          {f.type === "boolean"
                            ? o === "true"
                              ? "Yes"
                              : "No"
                            : o}
                        </option>
                      ),
                    )}
                  </select>
                ) : (
                  <input
                    required={f.required}
                    type={f.type === "number" ? "number" : "text"}
                    step="any"
                    maxLength={2000}
                    value={answers[f.key] ?? ""}
                    onChange={(e) =>
                      setAnswers({
                        ...answers,
                        [f.key]:
                          f.type === "number" && e.target.value !== ""
                            ? Number(e.target.value)
                            : e.target.value,
                      })
                    }
                  />
                )}
              </Field>
            ))}
          </fieldset>
        </>
      )}
      <ErrorMessage message={error} />
      <button className="primary full" disabled={busy || !template}>
        {busy ? "Submitting…" : "Submit service request"}
        <ArrowRight size={16} />
      </button>
    </form>
  );
}
