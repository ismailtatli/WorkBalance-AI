import { useEffect, useState, useRef, type FormEvent } from 'react';
import { api, send, sendVersioned } from '../api';
import { TableScroll, ErrorMessage, Field } from '../components';

type Account = { id: number; name: string; email: string; role: string; customer_id: number | null; active: boolean; version: number };
type Directory = { users: Account[]; customers: { id: number; name: string }[]; active_administrators: number };
const roles: Record<string, string> = { TECHNICIAN: 'Teknisyen', SERVICE_MANAGER: 'Servis yöneticisi', ADMINISTRATOR: 'Sistem yöneticisi', CUSTOMER: 'Müşteri' };
const blank = () => ({ name: '', email: '', password: '', role: 'TECHNICIAN', customer_id: '', active: true });
function errorMessage(error: unknown) {
  const message = (error as Error).message;
  return ({ 'Sign in to continue.': 'Oturumunuz sona erdi. Yeniden giriş yapın.',
    'Account is inactive.': 'Hesap etkin değil. Yöneticinize başvurun.',
    'Invalid CSRF token.': 'Oturum doğrulanamadı. Sayfayı yenileyip yeniden deneyin.' } as Record<string, string>)[message]
    || (error instanceof TypeError ? 'Bağlantı kurulamadı. Bağlantınızı kontrol edip yeniden deneyin.' : message.replace(/^STALE_VERSION:\s*/, ''));
}

export default function UserManagement({ currentUserId, onIdentityChange }: {
  currentUserId: number; onIdentityChange: (name: string, requiresSignIn: boolean) => void;
}) {
  const editor = useRef<HTMLFormElement>(null);
  const [directory, setDirectory] = useState<Directory | null>(null);
  const [editing, setEditing] = useState<Account | null>(null);
  const [form, setForm] = useState(blank);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  async function load() {
    setBusy(true); setError('');
    try { setDirectory(await api<Directory>('/admin/users')); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, []);
  useEffect(() => {
    if (open) editor.current?.querySelector<HTMLInputElement>('input:not(:disabled)')?.focus();
  }, [open, editing?.id]);
  function start(account: Account | null) {
    setEditing(account); setForm(account ? { ...blank(), ...account, customer_id: String(account.customer_id || '') } : blank());
    setError(''); setNotice(''); setOpen(true);
  }
  const lastAdministrator = !!editing && editing.active && editing.role === 'ADMINISTRATOR' && directory?.active_administrators === 1;
  async function save(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('');
    try {
      const result = await api<Account & { requires_sign_in?: boolean }>(editing ? `/admin/users/${editing.id}` : '/admin/users',
        editing ? sendVersioned('PATCH', { name: form.name, role: form.role, active: form.active }, editing.version)
          : send('POST', { ...form, customer_id: form.role === 'CUSTOMER' ? Number(form.customer_id) : null }));
      setOpen(false); setEditing(null); setForm(blank());
      if (result.id === currentUserId) {
        onIdentityChange(result.name, !!result.requires_sign_in);
        if (result.requires_sign_in) return;
      }
      setNotice('Kullanıcı kaydedildi. Rol veya hesap durumu değiştiyse mevcut oturumlar kapatıldı.');
      await load();
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  return <section className="panel" aria-label="Kullanıcı yönetimi">
    <div className="panel-heading"><div><h2>Kullanıcı yönetimi</h2>
      <p>Hesapları, rolleri ve erişim durumunu yönetin. Geçmiş kayıtlar korunur.</p></div>
      <div className="button-row"><button disabled={busy} onClick={() => { setOpen(false); setForm(blank()); void load(); }}>Listeyi yenile</button>
        <button className="primary" disabled={busy} onClick={() => start(null)}>Kullanıcı oluştur</button></div></div>
    <ErrorMessage message={error} />
    {notice && <p role="status" className="notice">{notice}</p>}
    {busy && <p role="status">İşlem sürüyor…</p>}
    {open && <form ref={editor} className="form-stack user-editor" onSubmit={save} aria-label={editing ? 'Kullanıcı düzenle' : 'Yeni kullanıcı'}>
      <h3>{editing ? `${editing.name} — hesabı düzenle` : 'Yeni kullanıcı'}</h3>
      <div className="form-row">
        <Field name="Ad soyad"><input required minLength={2} maxLength={120} value={form.name} disabled={busy} onChange={e => setForm({ ...form, name: e.target.value })} /></Field>
        <Field name="E-posta"><input type="email" required maxLength={254} autoComplete="off" value={form.email} disabled={busy || !!editing} onChange={e => setForm({ ...form, email: e.target.value })} /></Field>
        {!editing && <Field name="İlk giriş parolası"><input type="password" required minLength={12} maxLength={128} autoComplete="new-password" value={form.password} disabled={busy} onChange={e => setForm({ ...form, password: e.target.value })} /></Field>}
        <Field name="Rol"><select value={form.role} disabled={busy || lastAdministrator || editing?.role === 'CUSTOMER'} onChange={e => setForm({ ...form, role: e.target.value, customer_id: '' })}>
          {Object.entries(roles).filter(([role]) => !editing || (editing.role === 'CUSTOMER' ? role === 'CUSTOMER' : role !== 'CUSTOMER')).map(([value, title]) => <option key={value} value={value}>{title}</option>)}</select></Field>
        {form.role === 'CUSTOMER' && <Field name="Müşteri kurumu"><select required value={form.customer_id} disabled={busy || !!editing} onChange={e => setForm({ ...form, customer_id: e.target.value })}>
          <option value="">Kurum seçin</option>{directory?.customers.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>}
        <Field name="Hesap durumu"><select value={String(form.active)} disabled={busy || lastAdministrator} onChange={e => setForm({ ...form, active: e.target.value === 'true' })}><option value="true">Etkin</option><option value="false">Devre dışı</option></select></Field>
      </div>
      {lastAdministrator && <p>Son etkin yöneticinin rolü ve hesap durumu değiştirilemez.</p>}
      {editing && <p>E-posta ve müşteri sahipliği korunur. Rol veya hesap durumu değişikliği mevcut oturumları kapatır; kendi hesabınızı değiştirirseniz yeniden giriş gerekir.</p>}
      {!editing && <p>Parola 12–128 karakter olmalıdır. Teknisyen hesabı için çalışma profili ve yeterlilikler ayrıca tanımlanmalıdır.</p>}
      <div className="button-row"><button type="submit" className="primary" disabled={busy}>Kaydet</button><button type="button" disabled={busy} onClick={() => { setOpen(false); setForm(blank()); setError(''); }}>Vazgeç</button></div>
    </form>}
    {directory && <TableScroll label="Kayıtlı hesaplar"><table><caption>Kayıtlı kullanıcılar ({directory.users.length})</caption><thead><tr><th>Ad soyad / e-posta</th><th>Rol</th><th>Kurum</th><th>Durum</th><th>İşlem</th></tr></thead>
      <tbody>{directory.users.map(account => <tr key={account.id}><td><strong>{account.name}</strong><div>{account.email}</div></td><td>{roles[account.role]}</td>
        <td>{directory.customers.find(c => c.id === account.customer_id)?.name || '—'}</td><td>{account.active ? 'Etkin' : 'Devre dışı'}</td>
        <td><button disabled={busy} aria-label={`${account.name} hesabını düzenle`} onClick={() => start(account)}>Düzenle</button></td></tr>)}</tbody></table>
      {!directory.users.length && <p>Kayıtlı kullanıcı bulunamadı.</p>}</TableScroll>}
  </section>;
}
