import {number} from '../locale';
import { useEffect, useState } from "react";
import { api, send, type Row } from "../api";
import { TableScroll, Field, ErrorMessage, Modal, Badge } from "../components";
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
          <h2>Doğrulanmış servisler ve isteğe bağlı geri bildirim</h2>
          <p>
            Burada yalnızca kurumunuza ait, yönetici tarafından doğrulanmış ziyaretler görünür. Geri bildirim isteğe bağlıdır ve özel teknisyen raporlarından ayrıdır.
          </p>
        </div>
      </div>
      <ErrorMessage message={error} />
      {!loaded && (
        <div className="empty" role="status">
          Doğrulanmış servis geçmişi yükleniyor…
        </div>
      )}
      {loaded && !items.length && (
        <div className="empty">
          Geri bildirim verilebilecek doğrulanmış ziyaret yok.
        </div>
      )}
      {items.length > 0 && (
        <TableScroll label="Doğrulanmış servisler">
          <table>
            <thead>
              <tr>
                <th>İŞ EMRİ</th>
                <th>MAKİNE / SERVİS</th>
                <th>DOĞRULANMIŞ SONUÇ</th>
                <th>GERİ BİLDİRİMİNİZ</th>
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
                      `${number(v.feedback.rating)} / 5 · Gönderildi`
                    ) : (
                      <button
                        className="text-button"
                        onClick={() => {
                          setSelected(v);
                          setError("");
                        }}
                      >
                        İsteğe bağlı geri bildirim ver
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      )}
      {selected && (
        <Modal
          title={`Müşteri geri bildirimi · ${selected.work_order_reference}`}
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
              Kimliği doğrulanmış geri bildirim isteğe bağlıdır. Ziyaret başına tek gönderim kanıt olarak saklanır ve üzerine yazılamaz.
            </p>
            <Field name="Müşteri değerlendirmesi">
              <select name="rating" required>
                <option value="">Değerlendirme seçin</option>
                {[1, 2, 3, 4, 5].map((v) => (
                  <option key={v} value={v}>
                    {v} / 5
                  </option>
                ))}
              </select>
            </Field>
            <Field name="İsteğe bağlı yorum">
              <textarea name="comment" maxLength={1000} />
            </Field>
            <ErrorMessage message={error} />
            <button className="primary" disabled={busy}>
              Müşteri geri bildirimini gönder
            </button>
          </form>
        </Modal>
      )}
    </section>
  );
}
