import {text, number} from '../locale';
import { useEffect, useState, type FormEvent } from "react";
import { api, sendVersioned, type Row, type TemplateField } from "../api";
import { Badge, ErrorMessage, Field, Modal, priorities } from "../components";
import { ArrowRight, Check, ChevronRight, Layers3, Plus } from "lucide-react";
import { requestTime as formatTime, requestLabel as label, requestError } from './requestText';
import RequestForm from './RequestForm';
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
  const [editing, setEditing] = useState(false);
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
                if (active) setError(requestError(e));
              });
        }
      })
      .catch((e) => {
        if (active) setError(requestError(e));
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
      if (String(values.note || '').trim().length < 5) throw new Error('İşlem gerekçesi en az 5 karakter olmalıdır.');
      await api(
        isOrder
          ? `/work-orders/${detail!.work_order.id}`
          : `/requests/${id}/review`,
        isOrder ? sendVersioned("PATCH", values, detail!.work_order.version) : sendVersioned("POST", values, detail!.version),
      );
      setVersion((v) => v + 1);
      refresh(isOrder ? "İş emri durumu güncellendi." : "Talep incelemesi kaydedildi.");
    } catch (e) {
      setError(requestError(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="modal-body request-detail">
      <ErrorMessage message={error} />
      <button className="text-button" disabled={busy} onClick={() => { setEditing(false); setError(''); setVersion(v => v + 1); }}>Güncel kaydı yükle</button>
      {!detail ? (
        <p>Talep yükleniyor…</p>
      ) : (
        <>
          <div className="request-context">
            <div className="detail-title">
              <span className="eyebrow">{detail.reference}</span>
              <span className={`badge ${detail.status.toLowerCase()}`}>{label(detail.status)}</span>
            </div>
            <h2>{detail.summary}</h2>
            <p className="description">{detail.description}</p>
            <dl className="detail-grid">
              <dt>Müşteri</dt>
              <dd>{detail.customer}</dd>
              <dt>Makine / tesis</dt>
              <dd>
                {detail.machine} · {detail.site}
              </dd>
              <dt>Müşteri aciliyeti</dt>
              <dd>{label(detail.customer_urgency)}</dd>
              <dt>Yönetici önceliği</dt>
              <dd>
                {detail.manager_priority
                  ? label(detail.manager_priority)
                  : "Henüz belirlenmedi"}
              </dd>
              <dt>Oluşturulma</dt>
              <dd>{formatTime(detail.created_at, detail.site_timezone)}</dd>
              <dt>Form</dt>
              <dd>
                {text(detail.template_snapshot.name)} · v
                {detail.template_snapshot.version}
              </dd>
              <dt>Servis türü</dt><dd>{detail.service_type ? label(detail.service_type) : 'Eski kayıtta belirtilmemiş'}</dd>
              <dt>İletişim kişisi</dt><dd>{detail.contact_name || 'Belirtilmedi'}</dd>
              <dt>E-posta / telefon</dt><dd>{[detail.contact_email, detail.contact_phone].filter(Boolean).join(' · ') || 'Belirtilmedi'}</dd>
              <dt>Tercih edilen aralık</dt><dd>{detail.preferred_start ? `${formatTime(detail.preferred_start, detail.site_timezone)} → ${formatTime(detail.preferred_end, detail.site_timezone)}` : 'Belirtilmedi'} (randevu değildir)</dd>
            </dl>
            <h3>Kayıtlı değerlendirme</h3>
            <dl className="detail-grid">
              {detail.template_snapshot.fields.map((f: TemplateField) => (
                <div className="dl-row" key={f.key}>
                  <dt>{text(f.label)}</dt>
                  <dd>
                    {typeof detail.answers[f.key] === "boolean"
                      ? detail.answers[f.key]
                        ? "Evet"
                        : "Hayır"
                      : (typeof detail.answers[f.key] === "number" ? number(detail.answers[f.key]) : detail.answers[f.key] ?? "Belirtilmedi")}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="work-order-context">
            {!canReview && ['DRAFT', 'NEEDS_INFORMATION'].includes(detail.status) && <>
              <button className="primary" onClick={() => setEditing(!editing)}>{editing ? 'Düzenlemeyi kapat' : 'Talebi düzenle'}</button>
              {editing && <RequestForm key={`${detail.id}-${detail.version}`} initial={detail} machines={[]} onSuccess={record => {
                setEditing(false); setError(''); setVersion(v => v + 1);
                refresh(record.status === 'SUBMITTED' ? 'Talep incelemeye gönderildi.' : 'Talep kaydedildi.');
              }} />}
            </>}
            {detail.review_note && (
              <div className="template-note">
                İnceleme notu: {detail.review_note}
              </div>
            )}
            {canReview && detail.status === "SUBMITTED" && (
              <form
                noValidate
                className="review-form form-stack"
                onSubmit={(e) => submit(e, false)}
              >
                <h3>Yönetici incelemesi</h3>
                <div className="form-row">
                  <Field name="Karar">
                    <select name="decision">
                      <option value="ACCEPT">Kabul et ve iş emri oluştur</option>
                      <option value="REJECT">Talebi reddet</option>
                      <option value="REQUEST_INFORMATION">Ek bilgi iste</option>
                    </select>
                  </Field>
                  <Field name="Yönetici önceliği">
                    <select name="manager_priority" defaultValue="NORMAL">
                      {priorities.map((p) => (
                        <option key={p} value={p}>{label(p)}</option>
                      ))}
                    </select>
                  </Field>
                </div>
                <Field name="İnceleme gerekçesi">
                  <textarea
                    name="note"
                    required
                    minLength={5}
                    maxLength={2000}
                    rows={2}
                  />
                </Field>
                <button disabled={busy} className="primary">
                  {busy ? "Kaydediliyor…" : "Kararı kaydet"}
                  <Check size={16} />
                </button>
              </form>
            )}
            {detail.work_order && (
              <section className="review-form">
                <div className="detail-title">
                  <h3>{detail.work_order.reference}</h3>
                  <span className={`badge ${detail.work_order.status.toLowerCase()}`}>{label(detail.work_order.status)}</span>
                </div>
                <p className="help">
                  Planlama, atama ve servis işlemleri saha operasyonları ekranındadır.
                </p>
                {canReview &&
                  ["OPEN", "ON_HOLD"].includes(detail.work_order.status) && (
                    <form
                      className="form-stack"
                      onSubmit={(e) => submit(e, true)}
                    >
                      <p className="help">
                        Mevcut durum: {label(detail.work_order.status)}. Yeni durum seçip gerekçe gönderdiğinizde geçiş uygulanır.
                      </p>
                      <Field name="Yeni iş emri durumu">
                        <select name="status" required defaultValue="">
                          <option value="" disabled>
                            Yeni durum seçin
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
                      <Field name="Durum değişikliği gerekçesi">
                        <input
                          name="note"
                          required
                          minLength={5}
                          maxLength={2000}
                        />
                      </Field>
                      <button className="secondary" disabled={busy}>
                        İş emrini güncelle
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
                İş emrini saha operasyonlarında aç
                <ArrowRight size={16} />
              </button>
            )}
            {timeline && (
              <section className="linked-appointments">
                <h3>Bağlı randevular ve servis ziyaretleri</h3>
                {timeline.appointments.map((a: Row) => (
                  <article className="linked-appointment" key={a.booking_id}>
                    <div>
                      <strong>
                        Randevu #{a.booking_id} · Ziyaret #{a.visit_id}
                      </strong>
                      <span className="badge">{label(a.visit_status || a.booking_status)}</span>
                    </div>
                    <p>
                      {a.technician} ·{" "}
                      {formatTime(a.starts_at, detail.site_timezone)} →{" "}
                      {formatTime(a.ends_at, detail.site_timezone)}
                    </p>
                    {a.outcome && (
                      <span className="help">
                        Yönetici tarafından doğrulanan sonuç: {label(a.outcome)}
                      </span>
                    )}
                  </article>
                ))}
                {!timeline.appointments.length && (
                  <p className="help">
                    Henüz onaylı randevu yok. Önce planlama ve uygunluk doğrulanmalıdır.
                  </p>
                )}
              </section>
            )}
          </div>
          <section className="request-audit">
            <h3 className="audit-heading">İşlem ve denetim geçmişi</h3>
            <ol className="timeline">
              {detail.audit.map((a: Row) => (
                <li key={a.id}>
                  <span className="timeline-dot" />
                  <strong>{label(a.action)}</strong>
                  <small>
                    {a.actor} · {formatTime(a.created_at, detail.site_timezone)}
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
