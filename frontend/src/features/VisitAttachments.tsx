import {useEffect, useRef, useState, type FormEvent} from 'react';
import {api, type Row} from '../api';
import {ErrorMessage, Field} from '../components';

const maxBytes = 8 * 1024 * 1024;
function message(error: unknown) {
  const value = error instanceof Error ? error.message : '';
  if (/Sign in|Account is inactive|CSRF|Oturum/.test(value)) return 'Oturumunuz sona ermiş olabilir. Yeniden giriş yapın.';
  if (/Failed to fetch|NetworkError|Request failed|permitted for your role/.test(value) || !value)
    return 'Dosya işlemi tamamlanamadı. Bağlantınızı kontrol edip listeyi yenileyin.';
  return value;
}

export default function VisitAttachments({visit, onChange, onBusy, disabled}: {
  visit: Row; onChange: (visit: Row) => void; onBusy: (busy: boolean) => void; disabled: boolean;
}) {
  const [file, setFile] = useState<File | null>(null), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false), [preview, setPreview] = useState<{url: string; name: string} | null>(null);
  const files: Row[] = visit.attachments || [];
  const mounted = useRef(true);
  useEffect(() => {mounted.current = true; return () => {mounted.current = false;};}, []);
  useEffect(() => () => {if (preview) URL.revokeObjectURL(preview.url);}, [preview]);
  useEffect(() => {if (!visit.can_view_attachments) setPreview(null);}, [visit.can_view_attachments]);
  const blocked = disabled || busy;
  function working(value: boolean) {setBusy(value); onBusy(value);}
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setNotice('');
    if (!file) {setError('Bir fotoğraf veya PDF belgesi seçin.'); return;}
    if (!/\.(jpe?g|png|pdf)$/i.test(file.name)) {setError('Yalnızca JPEG, PNG veya PDF dosyası seçin.'); return;}
    if (!file.size || file.size > maxBytes) {setError('Dosya boş olmamalı ve en fazla 8 MiB olmalıdır.'); return;}
    if (files.length >= 10) {setError('Bir ziyarete en fazla 10 kanıt dosyası eklenebilir.'); return;}
    const form = event.currentTarget;
    working(true);
    try {
      const result = await api(`/visits/${visit.id}/attachments?filename=${encodeURIComponent(file.name)}`, {
        method: 'POST', body: file,
        headers: {'Content-Type': file.type || 'application/octet-stream', 'If-Match': `"${visit.version}"`},
      });
      if (mounted.current) {onChange(result); form.reset(); setFile(null); setNotice('Kanıt dosyası kaydedildi; servis geçmişi korundu.');}
    } catch (e) {if (mounted.current) setError(message(e));}
    finally {if (mounted.current) working(false);}
  }
  async function open(item: Row, show: boolean) {
    setError(''); setNotice(''); working(true);
    try {
      const response = await fetch(`/api/visits/${visit.id}/attachments/${item.id}/download`, {credentials: 'same-origin'});
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Dosya okunamadı. Yetkinizi ve dosya listesini kontrol edin.');
      }
      const blob = await response.blob();
      if (!mounted.current) return;
      const url = URL.createObjectURL(blob);
      if (show) setPreview({url, name: item.filename});
      else {
        const anchor = document.createElement('a'); anchor.href = url; anchor.download = item.filename;
        document.body.appendChild(anchor); anchor.click(); anchor.remove();
        const release = URL.revokeObjectURL.bind(URL);
        setTimeout(() => release(url), 1000);
      }
    } catch (e) {if (mounted.current) {setError(message(e)); setPreview(null);}}
    finally {if (mounted.current) working(false);}
  }
  async function refresh() {
    setError(''); working(true);
    try {
      const current = await api(`/visits/${visit.id}`);
      if (mounted.current) {onChange(current); setNotice('Dosya listesi güncellendi.');}
    } catch (e) {if (mounted.current) setError(message(e));}
    finally {if (mounted.current) working(false);}
  }
  return <section className="form-stack submitted-report" aria-label="Servis kanıt dosyaları">
    <h3>Servis kanıt dosyaları</h3>
    <p className="help">JPEG/PNG fotoğraf veya şifresiz, etkileşimsiz PDF. Dosya başına 8 MiB, ziyaret başına 10 dosya; fotoğraflar en fazla 16 megapiksel, PDF en fazla 100 sayfa olabilir. Kanıtlar silinmez veya üzerine yazılmaz.</p>
    <ErrorMessage message={error} />
    {notice && <p role="status">{notice}</p>}
    {!visit.can_view_attachments ? <p>Ek dosyaları görmek için ilgili ekip kanıt erişim izni gereklidir.</p> : <>
      {files.length ? <ul className="evidence-files">{files.map(item => <li key={item.id}>
        <strong>{item.filename}</strong>
        <span className="cell-secondary">{Math.ceil(item.size_bytes / 1024)} KiB · {item.media_type === 'application/pdf' ? 'PDF belgesi' : 'Fotoğraf'}</span>
        <div className="form-row">
          {item.media_type.startsWith('image/') && <button type="button" disabled={blocked} onClick={() => open(item, true)} aria-label={`${item.filename} önizle`}>Önizle</button>}
          <button type="button" disabled={blocked} onClick={() => open(item, false)} aria-label={`${item.filename} indir`}>İndir</button>
        </div>
      </li>)}</ul> : <p>Henüz kanıt dosyası eklenmemiş.</p>}
      {preview && <figure className="evidence-preview">
        <img src={preview.url} alt={`${preview.name} önizlemesi`} />
        <figcaption>{preview.name}</figcaption>
        <button type="button" onClick={() => setPreview(null)}>Önizlemeyi kapat</button>
      </figure>}
      {visit.can_upload_attachments ? <form className="form-stack" onSubmit={upload}>
        <Field name="Fotoğraf veya PDF seçin"><input type="file" accept=".jpg,.jpeg,.png,.pdf" disabled={blocked || files.length >= 10}
          onChange={e => {setFile(e.target.files?.[0] || null); setError(''); setNotice('');}} /></Field>
        <button type="submit" className="primary" disabled={blocked || files.length >= 10}>{busy ? 'İşleniyor…' : 'Kanıt dosyasını yükle'}</button>
      </form> : <p className="help">Bu aşamada yeni dosya eklenemez. Atanmış teknisyen yalnızca sahadaki veya düzeltmeye dönen açık servise dosya ekleyebilir.</p>}
      <button type="button" disabled={blocked} onClick={refresh}>Dosya listesini yenile</button>
    </>}
  </section>;
}
