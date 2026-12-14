import {text} from '../locale';
import { useEffect, useState, type FormEvent } from "react";
import { api, send, sendVersioned, label, type Row, type TemplateField } from "../api";
import { TableScroll, Badge, ErrorMessage, Field, Modal, priorities } from "../components";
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
      label: "Arıza kodu",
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
      refresh("Katalog değişikliği kaydedildi ve denetim geçmişine işlendi.");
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
          label: "Arıza kodu",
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
          <h2>Operasyon kataloğu</h2>
          <p>
            Müşteri ekipmanlarını yönetin ve değiştirilemez servis form sürümleri yayımlayın.
          </p>
        </div>
        <button className="primary" onClick={() => start()}>
          <Plus size={16} />
          {{customers: 'Müşteri ekle', sites: 'Tesis ekle', models: 'Model ekle', machines: 'Makine ekle', templates: 'Şablon sürümü ekle'}[tab]}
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
      <TableScroll label="Katalog kayıtları">
        <table>
          <thead>
            <tr>
              <th>KAYIT</th>
              <th>AYRINTILAR</th>
              <th>DURUM</th>
              <th>İŞLEM</th>
            </tr>
          </thead>
          <tbody>
            {data[tab]?.map((r: Row) => (
              <tr key={r.id}>
                <td>
                  <strong>{tab === 'templates' ? text(r.name) : r.name || r.asset_tag}</strong>
                  <span className="cell-secondary">ID {r.id}</span>
                </td>
                <td>
                  {tab === "templates"
                    ? `${data.models?.find((m: Row) => m.id === r.model_id)?.name} · Sürüm ${r.version}`
                    : r.address ||
                      r.manufacturer ||
                      r.serial_number ||
                      (r.synthetic
                        ? "Sentetik geliştirme müşterisi"
                        : "Müşteri hesabı")}
                </td>
                <td>
                  {tab === "templates" || tab === "machines" ? (
                    <Badge value={r.active ? "ACTIVE" : "INACTIVE"} />
                  ) : (
                    "Kayıtlı"
                  )}
                </td>
                <td>
                  {
                    <button className="text-button" onClick={() => start(r)}>
                      {tab === "templates" ? "Yeni sürüm" : "Düzenle"}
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
                          refresh("Şablon kullanımdan kaldırıldı.");
                        } catch (e) {
                          setError((e as Error).message);
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Kullanımdan kaldır
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
      {editing && (
        <Modal
          title={`${({customers: 'Müşteri', sites: 'Tesis', models: 'Model', machines: 'Makine', templates: 'Şablon sürümü'} as Record<string, string>)[tab]} ${editing.id && tab !== 'templates' ? 'düzenle' : 'oluştur'}`}
          close={() => setEditing(null)}
        >
          <form className="modal-body form-stack" onSubmit={submit}>
            {["customers", "sites", "models", "templates"].includes(tab) && (
              <Field name="Ad">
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
              <Field name="Üretici">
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
              <Field name="Müşteri">
                <select
                  name="customer_id"
                  required
                  value={customerId}
                  onChange={(e) => setCustomerId(e.target.value)}
                >
                  <option value="">Müşteri seçin</option>
                  {data.customers.map((c: Row) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            {tab === "sites" && (
              <Field name="Adres">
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
              <Field name="Tesis">
                <select name="site_id" required key={customerId}>
                  <option value="">Tesis seçin</option>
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
              <Field name="Makine modeli">
                <select
                  name="model_id"
                  required
                  defaultValue={editing.model_id || ""}
                >
                  <option value="">Model seçin</option>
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
                <Field name="Varlık etiketi">
                  <input
                    name="asset_tag"
                    required
                    minLength={2}
                    maxLength={80}
                    defaultValue={editing.asset_tag || ""}
                  />
                </Field>
                <Field name="Seri numarası">
                  <input
                    name="serial_number"
                    required
                    minLength={2}
                    maxLength={120}
                    defaultValue={editing.serial_number || ""}
                  />
                </Field>
                {editing.id && (
                  <Field name="Etkin">
                    <select name="active" defaultValue={String(editing.active)}>
                      <option value="true">Etkin</option>
                      <option value="false">Devre dışı</option>
                    </select>
                  </Field>
                )}
              </>
            )}
            {tab === "templates" && (
              <>
                <p className="help">
                  Yayımlama, makine modeline özel yeni sürümü oluşturur ve önceki sürümü kullanımdan kaldırır. Mevcut talepler, gönderildikleri değerlendirmeyi korur.
                </p>
                {fields.map((f, i) => (
                  <fieldset key={i}>
                    <legend>Değerlendirme alanı {i + 1}</legend>
                    <div className="form-row">
                      <Field name="Anahtar">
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
                      <Field name="Alan etiketi">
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
                      <Field name="Tür">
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
                            <option key={t} value={t}>{label(t)}</option>
                          ))}
                        </select>
                      </Field>
                      <Field name="Zorunlu">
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
                          <option value="true">Evet</option>
                          <option value="false">Hayır</option>
                        </select>
                      </Field>
                    </div>
                    {f.type === "select" && (
                      <Field name="Seçenekler (virgülle ayrılmış)">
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
                        Alanı kaldır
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
                  Değerlendirme alanı ekle
                </button>
              </>
            )}
            <ErrorMessage message={error} />
            <button className="primary full" disabled={busy}>
              {busy
                ? "Kaydediliyor…"
                : tab === "templates"
                  ? "Şablon sürümünü yayımla"
                  : "Kaydı kaydet"}
              <Check size={16} />
            </button>
          </form>
        </Modal>
      )}
    </section>
  );
}
