import {number} from '../locale';
import { useState, type FormEvent } from "react";
import { ArrowRight, Check, Plus, ShieldCheck } from "lucide-react";
import { api, send, label, type Row } from "../api";
import { TableScroll, Badge, ErrorMessage, Field } from "../components";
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
        <span className="help">Seçilen yöntem: {label(run.method)}</span>
        <span className="help">{run.policy_version}</span>
      </div>
      <p className="help">
        {cp.global_lexicographic_optimum
          ? "CP-SAT karşılaştırması: listelenen aday zaman aralıklarında tüm öncelik sıralı aşamaların en iyi sonucu verdiği doğrulandı."
          : "Genel öncelik sıralı en iyi sonuç doğrulanamadı. CP-SAT tüm aşamaları doğrulayamadığında güvenli ve tekrarlanabilir temel yöntem kullanılır."}{" "}
        Çözücü aşamaları: {run.stage_statuses.map(label).join(" → ")}.
      </p>
      <TableScroll label="Yöntem karşılaştırması">
        <table>
          <thead>
            <tr>
              <th>YÖNTEM</th>
              <th>ATANAN</th>
              <th>AĞIRLIKLI KAPSAMA</th>
              <th>TAHMİNİ YOL + İŞ YÜKÜ</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(run.comparisons).map(([method, raw]) => {
              const metric = raw as Row;
              return (
                <tr key={method}>
                  <td>{label(method)}</td>
                  <td>{number(metric.assigned_count)}</td>
                  <td>{number(metric.priority_weighted_coverage)}</td>
                  <td>{number(metric.estimated_travel_workload_cost)} dk</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableScroll>
      <p className="help break-text">
        Girdi SHA-256: {run.input_hash}. Matris:{" "}
        {run.input_snapshot.tables.travel_matrices.at(-1)?.version || "Eksik"}
        .
      </p>
      <Field name="Aday görünümü">
        <select
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setOffset(0);
          }}
        >
          <option value="SUMMARY">Teknisyen ve iş emri başına tek sonuç</option>
          <option value="ALL">Tüm aday kayıtları</option>
          <option value="SELECTED">Seçilen öneriler</option>
          <option value="EXCLUDED">Kapsam dışı teknisyenler</option>
        </select>
      </Field>
      <div className="candidate-list">
        {candidates.slice(offset, offset + 20).map((c) => {
          const order = data.orders.find((o: Row) => o.id === c.work_order_id),
            tech = data.technicians.find((t: Row) => t.id === c.technician_id);
          return (
            <article className="candidate" key={c.id}>
              <div className="detail-title">
                <strong>{tech?.name || `Teknisyen ${c.technician_id}`}</strong>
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
                  Tahmini yol süresi: {number(c.estimated_travel_minutes)} dk · Mevcut günlük servis iş yükü: {number(c.workload_minutes)} dk
                  {c.selected ? " · Seçilen öneri" : ""}
                </small>
              )}
              {c.exclusion_reasons.map((r: string) => (
                <span className="reason-code" key={r}>
                  {label(r)}
                </span>
              ))}
              {c.booking_reason && c.booking_reason !== "BOOKED" && (
                <span className="reason-code">{label(c.booking_reason)}</span>
              )}
              {c.eligible && !c.booking_reason && (
                <button
                  className="text-button"
                  onClick={() => setOverride(c.id)}
                >
                  Yönetici gerekçesiyle seç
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
          Önceki
        </button>
        <small>
          {candidates.length
            ? `${number(offset + 1)}–${number(Math.min(offset + 20, candidates.length))} / ${number(candidates.length)}`
            : "Aday yok"}
        </small>
        <button
          className="secondary"
          disabled={offset + 20 >= candidates.length}
          onClick={() => setOffset(offset + 20)}
        >
          Sonraki
        </button>
      </div>
      <h3>Kaydedilen rezervasyon sonuçları</h3>
      {run.bookings.map((b: Row) => (
        <p key={b.id}>
          Rezervasyon #{b.id} · <Badge value={b.status} /> · İş emri #
          {b.work_order_id}
        </p>
      ))}
      {!run.bookings.length && (
        <p className="help">
          Bu çalıştırmada rezervasyon kaydedilmedi. Öneri tek başına rezervasyon değildir.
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
          <Field name="Yönetici seçim gerekçesi">
            <textarea name="note" required minLength={10} maxLength={2000} />
          </Field>
          <p className="help">
            Aynı güncel durum rezervasyon doğrulaması uygulanır. Güncelliğini yitirmiş kanıtlar ve zorunlu kısıt ihlalleri atlanamaz.
          </p>
          <ErrorMessage message={error} />
          <button className="primary" disabled={busy}>
            Seçimi doğrula ve rezerve et
          </button>
        </form>
      )}
    </div>
  );
}
