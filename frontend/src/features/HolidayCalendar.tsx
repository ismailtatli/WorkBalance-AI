import {useEffect, useState, type FormEvent} from 'react';
import {api, sendVersioned, type Row} from '../api';
import {ErrorMessage, Field} from '../components';
import {requestError} from './requestText';

export default function HolidayCalendar({onSaved}: {onSaved: (message: string) => void}) {
  const [calendar, setCalendar] = useState<Row | null>(null), [dates, setDates] = useState('');
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  async function load() {
    setBusy(true); setError('');
    try {
      const value = await api('/scheduling/calendar');
      setCalendar(value); setDates((value.holidays || []).join('\n'));
    } catch (e) {setError(requestError(e));}
    finally {setBusy(false);}
  }
  useEffect(() => {void load();}, []);
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const result = await api('/scheduling/calendar', sendVersioned('PUT', {holidays: dates.split(/[\s,;]+/).filter(Boolean)}, calendar!.version));
      setCalendar(result); setDates(result.holidays.join('\n'));
      onSaved('Tatil takvimi kaydedildi; etkilenen rezervasyonlar yönetici incelemesine alındı.');
    } catch (e) {setError(requestError(e));}
    finally {setBusy(false);}
  }
  return <section className="configuration-body form-stack" aria-label="Tatil takvimi">
    <h3>Tatil takvimi</h3>
    <p className="help">Tatil tarihlerini açıkça tanımlayın; resmî tatiller otomatik aktarılmaz. Tarihler tesisin ve teknisyenin yerel saatine göre kontrol edilir. Tatil çalışması için teknisyen profilinde tarih onayı, haftalık vardiya ve servis/yol aralığını kapsayan uygunluk kaydı birlikte gerekir.</p>
    <ErrorMessage message={error} />
    {!calendar && !error && <p role="status">Takvim yükleniyor…</p>}
    {calendar && <form className="form-stack" onSubmit={save} noValidate>
      <Field name="Tatil tarihleri (YYYY-AA-GG)"><textarea rows={4} disabled={busy} value={dates} onChange={e => setDates(e.target.value)} /></Field>
      <p className="help">Her satıra bir tarih yazın. İki iş günlük ufuk tatilleri saymaz; onaylı tatil çalışması bu ufkun içindeki tarihlerde yapılabilir. Mevcut rezervasyonlar otomatik iptal edilmez.</p>
      <button className="primary" disabled={busy}>Tatil takvimini kaydet</button>
    </form>}
    <button type="button" disabled={busy} onClick={() => void load()}>Takvimi yenile</button>
  </section>;
}
