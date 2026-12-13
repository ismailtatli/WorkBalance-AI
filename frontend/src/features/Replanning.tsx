import {useState, type FormEvent} from 'react';
import {api, sendVersioned, type Row} from '../api';
import {ErrorMessage, Field} from '../components';
import {localValue, zonedISO, calendarTime} from './fieldTime';
import {requestError} from './requestText';

export default function Replanning({visit, onChange}: {visit: Row; onChange: (visit: Row) => void}) {
  const timezone = visit.site_timezone || 'Europe/Istanbul';
  const [start, setStart] = useState(localValue(visit.work_order.appointment_start || null, timezone));
  const [end, setEnd] = useState(localValue(visit.work_order.appointment_end || null, timezone));
  const [proposal, setProposal] = useState<Row | null>(null), [candidate, setCandidate] = useState('');
  const [note, setNote] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  async function options(event: FormEvent) {
    event.preventDefault(); setError(''); setBusy(true); setProposal(null); setCandidate('');
    try {
      if (!start || !end) throw new Error('Planlama başlangıç ve bitişini girin.');
      const result = await api(`/visits/${visit.id}/replanning-options`, sendVersioned('POST', {
        work_order_version: visit.work_order.version,
        appointment_start: zonedISO(start, timezone), appointment_end: zonedISO(end, timezone),
      }, visit.version));
      setProposal(result);
      setCandidate(String(result.options.find((row: Row) => row.selected)?.id || ''));
    } catch (e) {setError(requestError(e));}
    finally {setBusy(false);}
  }
  async function replace(event: FormEvent) {
    event.preventDefault(); setError(''); setBusy(true);
    try {
      if (!candidate || note.trim().length < 10) throw new Error('Bir alternatif seçin ve en az 10 karakterlik gerekçe girin.');
      const changed = await api(`/visits/${visit.id}/replace`, sendVersioned('POST', {
        candidate_id: Number(candidate), work_order_version: proposal!.work_order_version, note,
      }, proposal!.visit_version));
      onChange(changed);
    } catch (e) {setError(requestError(e));}
    finally {setBusy(false);}
  }
  function reset() {setProposal(null); setCandidate(''); setError('');}
  return <section className="form-stack" aria-label="Güvenli atama değişikliği">
    <h3>Teknisyen veya servis zamanını değiştir</h3>
    <p className="help">Mevcut onaylı rezervasyon, yeni atama başarıyla doğrulanıp kaydedilene kadar korunur. Yalnızca başlamamış ziyaretler değiştirilebilir. Mevcut iki iş günlük ufuk ve 15 dakikalık slot politikası geçerlidir. Saat dilimi: {timezone}.</p>
    <ErrorMessage message={error} />
    <form className="form-stack" onSubmit={options} noValidate>
      <div className="form-row">
        <Field name="Yeni planlama başlangıcı"><input type="datetime-local" disabled={busy} value={start} onChange={e => {setStart(e.target.value); reset();}} /></Field>
        <Field name="Yeni planlama bitişi"><input type="datetime-local" disabled={busy} value={end} onChange={e => {setEnd(e.target.value); reset();}} /></Field>
      </div>
      <button disabled={busy} type="submit">{busy ? 'Kontrol ediliyor…' : 'Uygun alternatifleri hesapla'}</button>
    </form>
    {proposal && (proposal.options.length ? <form className="form-stack" onSubmit={replace} noValidate>
      <p className="help">{proposal.fallback_used ? 'Çözücü optimal sonucu doğrulayamadı; doğrulanmış en erken uygun alternatif önerildi.' : 'CP-SAT önerisi ve diğer uygun alternatifler gösteriliyor.'} Seçim sırasında uygunluk yeniden doğrulanır.</p>
      <Field name="Alternatif teknisyen ve zaman"><select disabled={busy} value={candidate} onChange={e => setCandidate(e.target.value)}>
        <option value="">Alternatif seçin</option>{proposal.options.map((row: Row) => <option key={row.id} value={row.id}>{row.selected ? 'Önerilen · ' : ''}{row.technician} · {calendarTime(row.starts_at, timezone)} → {calendarTime(row.ends_at, timezone)}</option>)}
      </select></Field>
      <Field name="Atama değişikliği gerekçesi"><textarea disabled={busy} value={note} maxLength={2000} rows={3} onChange={e => setNote(e.target.value)} /></Field>
      <button disabled={busy} type="submit" className="primary">Yeni atamayı onayla</button>
    </form> : <p role="status">Bu aralıkta farklı ve uygun bir atama bulunamadı. Mevcut rezervasyon korunuyor; başka bir planlama aralığı seçin.</p>)}
    <p className="help">Eski sürüm veya kaynak değişikliği hatasında ziyaret listesini yenileyip kaydı yeniden açın. Hiçbir kısıt yönetici kararıyla atlanmaz.</p>
  </section>;
}
