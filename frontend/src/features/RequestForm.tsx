import {text} from '../locale';
import { useEffect, useState, type FormEvent } from 'react';
import { api, send, sendVersioned, type Row, type TemplateField } from '../api';
import { ErrorMessage, Field } from '../components';
import { localValue, zonedISO } from './fieldTime';
import { requestLabel, requestError } from './requestText';

export default function RequestForm({ machines, initialMachineId, initial, canDraft = false, onSuccess }: {
  machines: Row[]; initialMachineId?: number | null; initial?: Row; canDraft?: boolean; onSuccess: (record: Row) => void;
}) {
  const [machineId, setMachineId] = useState(String(initial?.machine_id || initialMachineId || ''));
  const [template, setTemplate] = useState<Row | null>(initial ? { ...initial.template_snapshot, id: initial.template_id } : null);
  const [values, setValues] = useState<Row>({ summary: '', description: '', customer_urgency: 'NORMAL', service_type: '', contact_name: '', contact_email: '', contact_phone: '', ...initial });
  const [answers, setAnswers] = useState<Row>(initial?.answers || {});
  const [recordVersion, setRecordVersion] = useState(initial?.version);
  const timezone = initial?.site_timezone || Intl.DateTimeFormat().resolvedOptions().timeZone;
  const [start, setStart] = useState(localValue(initial?.preferred_start || null, timezone));
  const [end, setEnd] = useState(localValue(initial?.preferred_end || null, timezone));
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [fetching, setFetching] = useState(false);
  useEffect(() => {
    if (initial) return;
    setTemplate(null); setAnswers({}); setError(''); setFetching(false);
    if (!machineId) return;
    let active = true;
    setFetching(true);
    api(`/machines/${machineId}/template`).then(t => { if (active) setTemplate(t); })
      .catch(e => { if (active) setError(requestError(e)); })
      .finally(() => { if (active) setFetching(false); });
    return () => { active = false; };
  }, [machineId, initial]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!template || busy) return;
    const saveOnly = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'save';
    setBusy(true); setError('');
    try {
      if (!!start !== !!end) throw new Error('Tercih edilen başlangıç ve bitişi birlikte girin.');
      const content = Object.fromEntries(['summary', 'description', 'customer_urgency', 'service_type', 'contact_name', 'contact_email', 'contact_phone'].map(key => [key, values[key] || (key === 'summary' || key === 'description' ? '' : null)]));
      const body = { ...content, answers, preferred_start: start ? zonedISO(start, timezone) : null, preferred_end: end ? zonedISO(end, timezone) : null };
      let result: Row;
      if (initial) {
        result = await api(`/requests/${initial.id}`, sendVersioned('PUT', body, recordVersion));
        setRecordVersion(result.version);
        if (!saveOnly) result = await api(`/requests/${initial.id}/submit`, sendVersioned('POST', {}, result.version));
      } else {
        result = await api(saveOnly ? '/requests/drafts' : '/requests', send('POST', { ...body, machine_id: Number(machineId), template_id: template.id }));
      }
      onSuccess(result);
    } catch (e) { setError(requestError(e)); }
    finally { setBusy(false); }
  }
  const change = (key: string, value: string) => setValues({ ...values, [key]: value });
  return <form noValidate aria-label="Servis talebi formu" className="modal-body form-stack request-lifecycle-form" onSubmit={submit}>
    {initial ? <p>Makine: {initial.machine} · Form ve makine bağlantısı korunur.</p> : <Field name="Makine"><select required value={machineId} disabled={busy} onChange={e => setMachineId(e.target.value)}>
      <option value="">Makine seçin</option>{machines.filter(m => m.active).map(m => <option value={m.id} key={m.id}>{m.asset_tag} · {m.model} · {m.customer}</option>)}
    </select></Field>}
    {fetching && <p role="status">Makineye özel güncel form yükleniyor…</p>}
    {template && <>
      <div className="template-note">{text(template.name)} · Sürüm {template.version}</div>
      <p className="help">Taslak eksik bilgilerle kaydedilebilir. Gönderirken özet, açıklama, servis türü, iletişim kişisi ve en az bir telefon veya e-posta zorunludur.</p>
      <Field name="Talep özeti"><input value={values.summary} disabled={busy} maxLength={200} onChange={e => change('summary', e.target.value)} /></Field>
      <Field name="Açıklama"><textarea value={values.description} disabled={busy} maxLength={5000} rows={3} onChange={e => change('description', e.target.value)} /></Field>
      <div className="form-row">
        <Field name="Servis türü"><select value={values.service_type || ''} disabled={busy} onChange={e => change('service_type', e.target.value)}><option value="">Servis türü seçin</option>{['REPAIR', 'MAINTENANCE', 'INSPECTION'].map(p => <option key={p} value={p}>{requestLabel(p)}</option>)}</select></Field>
        <Field name="Müşteri aciliyeti"><select value={values.customer_urgency} disabled={busy} onChange={e => change('customer_urgency', e.target.value)}>{['LOW', 'NORMAL', 'HIGH', 'CRITICAL'].map(p => <option key={p} value={p}>{requestLabel(p)}</option>)}</select></Field>
      </div>
      <p className="help">Müşteri aciliyeti iş etkisini belirtir; operasyonel önceliği servis yöneticisi belirler.</p>
      <Field name="İletişim kişisi"><input maxLength={120} value={values.contact_name || ''} disabled={busy} onChange={e => change('contact_name', e.target.value)} /></Field>
      <div className="form-row">
        <Field name="İletişim e-postası"><input type="email" maxLength={254} value={values.contact_email || ''} disabled={busy} onChange={e => change('contact_email', e.target.value)} /></Field>
        <Field name="İletişim telefonu"><input type="tel" maxLength={40} value={values.contact_phone || ''} disabled={busy} onChange={e => change('contact_phone', e.target.value)} /></Field>
      </div>
      <p className="help">Tercih edilen aralık isteğe bağlıdır ve randevu oluşturmaz. Saat dilimi: {timezone}.</p>
      <div className="form-row"><Field name="Tercih edilen başlangıç"><input type="datetime-local" value={start} disabled={busy} onChange={e => setStart(e.target.value)} /></Field>
        <Field name="Tercih edilen bitiş"><input type="datetime-local" value={end} disabled={busy} onChange={e => setEnd(e.target.value)} /></Field></div>
      <fieldset className="request-assessment" disabled={busy}><legend>Makineye özel değerlendirme</legend>
        {template.fields.map((field: TemplateField) => <Field key={field.key} name={`${field.label}${field.required ? ' *' : ''}`}>
          {field.type === 'boolean' || field.type === 'select' ? <select value={answers[field.key] === undefined ? '' : String(answers[field.key])} onChange={e => {
            const next = { ...answers };
            if (!e.target.value) delete next[field.key];
            else next[field.key] = field.type === 'boolean' ? e.target.value === 'true' : e.target.value;
            setAnswers(next);
          }}><option value="">Yanıt seçin</option>{(field.type === 'boolean' ? ['true', 'false'] : field.options).map(option => <option key={option} value={option}>{field.type === 'boolean' ? option === 'true' ? 'Evet' : 'Hayır' : option}</option>)}</select>
            : <input type={field.type === 'number' ? 'number' : 'text'} step="any" maxLength={2000} value={answers[field.key] ?? ''} onChange={e => {
              const next = { ...answers };
              if (e.target.value === '') delete next[field.key];
              else next[field.key] = field.type === 'number' ? Number(e.target.value) : e.target.value;
              setAnswers(next);
            }} />}
        </Field>)}
      </fieldset>
    </>}
    <ErrorMessage message={error} />
    <div className="button-row">
      {(canDraft || initial) && <button type="submit" value="save" disabled={busy || !template}>{initial ? 'Değişiklikleri kaydet' : 'Taslağı kaydet'}</button>}
      <button type="submit" value="submit" className="primary" disabled={busy || !template}>{busy ? 'Kaydediliyor…' : initial?.status === 'NEEDS_INFORMATION' ? 'Yeniden gönder' : 'Talebi gönder'}</button>
    </div>
  </form>;
}
