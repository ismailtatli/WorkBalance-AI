import { useEffect, useState, type FormEvent } from "react";
import { api, send, sendVersioned, label, type Row, type TemplateField } from "../api";
import { Badge, ErrorMessage, Field, Modal, priorities } from "../components";
import { ArrowRight, Check, ChevronRight, Layers3, Plus } from "lucide-react";
export default function Catalog({
  data,
  refresh,
}: {
  data: Row;
  refresh: (s: string) => void;
}) {
  const [tab, setTab] = useState("customers"),
    [editing, setEditing] = useState<Row | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [fields, setFields] = useState<TemplateField[]>([
    {
      key: "fault_code",
      label: "Fault code",
      type: "text",
      required: true,
      options: [],
    },
  ]);
  const [customerId, setCustomerId] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const values: Row = Object.fromEntries(new FormData(e.currentTarget));
    for (const k of ["customer_id", "model_id", "site_id"])
      if (k in values) values[k] = Number(values[k]);
    if (tab === "machines" && editing?.id)
      values.active = values.active === "true";
    if (tab === "templates") values.fields = fields;
    try {
      await api(
        `/admin/${tab}${editing?.id && tab !== "templates" ? "/" + editing.id : ""}`,
        editing?.id && ["sites", "machines"].includes(tab)
          ? sendVersioned("PATCH", values, editing.version)
          : send(editing?.id && tab !== "templates" ? "PATCH" : "POST", values),
      );
      setEditing(null);
      refresh("Catalog change saved and audited.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const start = (row: Row = {}) => {
    setEditing(row);
    setError("");
    setCustomerId(String(row.customer_id || ""));
    setFields(
      row.fields || [
        {
          key: "fault_code",
          label: "Fault code",
          type: "text",
          required: true,
          options: [],
        },
      ],
    );
  };
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>Operational catalog</h2>
          <p>
            Manage customer equipment and publish immutable service template
            versions.
          </p>
        </div>
        <button className="primary" onClick={() => start()}>
          <Plus size={16} />
          Add{" "}
          {tab === "templates"
            ? "template version"
            : tab === "customers"
              ? "customer"
              : tab === "sites"
                ? "site"
                : tab === "models"
                  ? "model"
                  : "machine"}
        </button>
      </div>
      <div className="tabs catalog-tabs">
        {["customers", "sites", "models", "machines", "templates"].map((t) => (
          <button
            key={t}
            className={t === tab ? "selected" : ""}
            onClick={() => {
              setTab(t);
              setEditing(null);
              setError("");
            }}
          >
            {label(t)}
          </button>
        ))}
      </div>
      <ErrorMessage message={error} />
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>RECORD</th>
              <th>DETAILS</th>
              <th>STATUS</th>
              <th>ACTION</th>
            </tr>
          </thead>
          <tbody>
            {data[tab]?.map((r: Row) => (
              <tr key={r.id}>
                <td>
                  <strong>{r.name || r.asset_tag}</strong>
                  <span className="cell-secondary">ID {r.id}</span>
                </td>
                <td>
                  {tab === "templates"
                    ? `${data.models?.find((m: Row) => m.id === r.model_id)?.name} · Version ${r.version}`
                    : r.address ||
                      r.manufacturer ||
                      r.serial_number ||
                      (r.synthetic
                        ? "Synthetic development customer"
                        : "Customer account")}
                </td>
                <td>
                  {tab === "templates" || tab === "machines" ? (
                    <Badge value={r.active ? "ACTIVE" : "INACTIVE"} />
                  ) : (
                    "Registered"
                  )}
                </td>
                <td>
                  {
                    <button className="text-button" onClick={() => start(r)}>
                      {tab === "templates" ? "New version" : "Edit"}
                      <ChevronRight size={15} />
                    </button>
                  }
                  {tab === "templates" && r.active && (
                    <button
                      className="text-button danger"
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          await api(`/admin/templates/${r.id}/retire`, {
                            method: "POST",
                          });
                          refresh("Template retired.");
                        } catch (e) {
                          setError((e as Error).message);
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Retire
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && (
        <Modal
          title={`${editing.id && tab !== "templates" ? "Edit" : "Create"} ${tab === "templates" ? "template version" : tab.slice(0, -1)}`}
          close={() => setEditing(null)}
        >
          <form className="modal-body form-stack" onSubmit={submit}>
            {["customers", "sites", "models", "templates"].includes(tab) && (
              <Field name="Name">
                <input
                  name="name"
                  required
                  minLength={2}
                  maxLength={tab === "models" ? 120 : 160}
                  defaultValue={editing.name || ""}
                />
              </Field>
            )}
            {tab === "models" && (
              <Field name="Manufacturer">
                <input
                  name="manufacturer"
                  required
                  minLength={2}
                  maxLength={120}
                  defaultValue={editing.manufacturer || ""}
                />
              </Field>
            )}
            {((tab === "sites" && !editing.id) ||
              (tab === "machines" && !editing.id)) && (
              <Field name="Customer">
                <select
                  name="customer_id"
                  required
                  value={customerId}
                  onChange={(e) => setCustomerId(e.target.value)}
                >
                  <option value="">Select customer</option>
                  {data.customers.map((c: Row) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            {tab === "sites" && (
              <Field name="Address">
                <input
                  name="address"
                  required
                  minLength={3}
                  maxLength={300}
                  defaultValue={editing.address || ""}
                />
              </Field>
            )}
            {tab === "machines" && !editing.id && (
              <Field name="Site">
                <select name="site_id" required key={customerId}>
                  <option value="">Select site</option>
                  {data.sites
                    .filter((s: Row) => s.customer_id === Number(customerId))
                    .map((s: Row) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                </select>
              </Field>
            )}
            {(tab === "templates" || (tab === "machines" && !editing.id)) && (
              <Field name="Machine model">
                <select
                  name="model_id"
                  required
                  defaultValue={editing.model_id || ""}
                >
                  <option value="">Select model</option>
                  {data.models.map((m: Row) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            {tab === "machines" && (
              <>
                <Field name="Asset tag">
                  <input
                    name="asset_tag"
                    required
                    minLength={2}
                    maxLength={80}
                    defaultValue={editing.asset_tag || ""}
                  />
                </Field>
                <Field name="Serial number">
                  <input
                    name="serial_number"
                    required
                    minLength={2}
                    maxLength={120}
                    defaultValue={editing.serial_number || ""}
                  />
                </Field>
                {editing.id && (
                  <Field name="Active">
                    <select name="active" defaultValue={String(editing.active)}>
                      <option value="true">Active</option>
                      <option value="false">Inactive</option>
                    </select>
                  </Field>
                )}
              </>
            )}
            {tab === "templates" && (
              <>
                <p className="help">
                  Publishing creates the next model-specific version and retires
                  the previous version. Existing requests retain their submitted
                  assessment.
                </p>
                {fields.map((f, i) => (
                  <fieldset key={i}>
                    <legend>Assessment field {i + 1}</legend>
                    <div className="form-row">
                      <Field name="Key">
                        <input
                          required
                          pattern="[a-z][a-z0-9_]{0,49}"
                          value={f.key}
                          onChange={(e) =>
                            setFields(
                              fields.map((v, n) =>
                                n === i ? { ...v, key: e.target.value } : v,
                              ),
                            )
                          }
                        />
                      </Field>
                      <Field name="Label">
                        <input
                          required
                          maxLength={100}
                          value={f.label}
                          onChange={(e) =>
                            setFields(
                              fields.map((v, n) =>
                                n === i ? { ...v, label: e.target.value } : v,
                              ),
                            )
                          }
                        />
                      </Field>
                    </div>
                    <div className="form-row">
                      <Field name="Type">
                        <select
                          value={f.type}
                          onChange={(e) =>
                            setFields(
                              fields.map((v, n) =>
                                n === i
                                  ? {
                                      ...v,
                                      type: e.target
                                        .value as TemplateField["type"],
                                      options: [],
                                    }
                                  : v,
                              ),
                            )
                          }
                        >
                          {["text", "number", "boolean", "select"].map((t) => (
                            <option key={t}>{t}</option>
                          ))}
                        </select>
                      </Field>
                      <Field name="Required">
                        <select
                          value={String(f.required)}
                          onChange={(e) =>
                            setFields(
                              fields.map((v, n) =>
                                n === i
                                  ? {
                                      ...v,
                                      required: e.target.value === "true",
                                    }
                                  : v,
                              ),
                            )
                          }
                        >
                          <option value="true">Yes</option>
                          <option value="false">No</option>
                        </select>
                      </Field>
                    </div>
                    {f.type === "select" && (
                      <Field name="Options (comma separated)">
                        <input
                          required
                          value={f.options.join(",")}
                          onChange={(e) =>
                            setFields(
                              fields.map((v, n) =>
                                n === i
                                  ? { ...v, options: e.target.value.split(",") }
                                  : v,
                              ),
                            )
                          }
                        />
                      </Field>
                    )}
                    {fields.length > 1 && (
                      <button
                        type="button"
                        className="text-button danger"
                        onClick={() =>
                          setFields(fields.filter((_, n) => n !== i))
                        }
                      >
                        Remove field
                      </button>
                    )}
                  </fieldset>
                ))}
                <button
                  className="secondary"
                  type="button"
                  disabled={fields.length >= 30}
                  onClick={() =>
                    setFields([
                      ...fields,
                      {
                        key: `field_${fields.length + 1}`,
                        label: "",
                        type: "text",
                        required: true,
                        options: [],
                      },
                    ])
                  }
                >
                  <Plus size={16} />
                  Add assessment field
                </button>
              </>
            )}
            <ErrorMessage message={error} />
            <button className="primary full" disabled={busy}>
              {busy
                ? "Saving…"
                : tab === "templates"
                  ? "Publish template version"
                  : "Save record"}
              <Check size={16} />
            </button>
          </form>
        </Modal>
      )}
    </section>
  );
}
