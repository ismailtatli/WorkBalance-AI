import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import UserManagement from './UserManagement';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const account = { id: 1, name: 'Ayşe Yönetici', email: 'ayse@example.test', role: 'ADMINISTRATOR', customer_id: null, active: true, version: 7 };
const technician = { ...account, id: 2, name: 'Can Teknisyen', email: 'can@example.test', role: 'TECHNICIAN', version: 3 };
const directory = { users: [account, technician], customers: [{ id: 8, name: 'Örnek Kurum' }], active_administrators: 1 };
const ok = (data: unknown) => ({ ok: true, status: 200, json: async () => data });

it('lists identities in Turkish and protects the last active administrator controls', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ok(directory)));
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  expect(await screen.findByText('can@example.test')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Ayşe Yönetici hesabını düzenle' }));
  expect(screen.getByLabelText('Rol')).toBeDisabled();
  expect(screen.getByLabelText('Hesap durumu')).toBeDisabled();
  expect(screen.getByLabelText('E-posta')).toBeDisabled();
  expect(screen.getByText('Son etkin yöneticinin rolü ve hesap durumu değiştirilemez.')).toBeVisible();
});

it('creates a customer with explicit ownership and preserves the initial password', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => options?.method === 'POST' ? ok({ ...technician, id: 3 }) : ok(directory));
  vi.stubGlobal('fetch', fetch);
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  await screen.findByText('can@example.test');
  await userEvent.click(screen.getByRole('button', { name: 'Kullanıcı oluştur' }));
  expect(screen.getByLabelText('Ad soyad')).toHaveFocus();
  expect(screen.getByRole('form', { name: 'Yeni kullanıcı' })).toHaveClass('user-editor');
  expect(screen.getByLabelText('Rol')).toHaveValue('TECHNICIAN');
  await userEvent.type(screen.getByLabelText('Ad soyad'), 'Deniz Müşteri');
  await userEvent.type(screen.getByLabelText('E-posta'), 'deniz@example.test');
  await userEvent.type(screen.getByLabelText('İlk giriş parolası'), '  Strong-Password-2026!  ');
  await userEvent.selectOptions(screen.getByLabelText('Rol'), 'CUSTOMER');
  await userEvent.selectOptions(screen.getByLabelText('Müşteri kurumu'), '8');
  await userEvent.click(screen.getByRole('button', { name: 'Kaydet' }));
  await screen.findByText(/Kullanıcı kaydedildi/);
  const [, options] = fetch.mock.calls.find(([, options]) => options?.method === 'POST')!;
  expect(JSON.parse(options!.body as string)).toEqual({ name: 'Deniz Müşteri', email: 'deniz@example.test', password: '  Strong-Password-2026!  ', role: 'CUSTOMER', customer_id: 8, active: true });
  expect(screen.queryByLabelText('İlk giriş parolası')).not.toBeInTheDocument();
});

it('sends the displayed version and keeps a rejected stale edit for reconsideration', async () => {
  const message = 'Kayıt değişmiş. Sayfayı yenileyip kararınızı yeniden değerlendirin.';
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => options?.method === 'PATCH'
    ? { ok: false, status: 409, json: async () => ({ detail: { reason: 'STALE_VERSION', message } }) } : ok(directory));
  vi.stubGlobal('fetch', fetch);
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Can Teknisyen hesabını düzenle' }));
  await userEvent.selectOptions(screen.getByLabelText('Hesap durumu'), 'false');
  await userEvent.click(screen.getByRole('button', { name: 'Kaydet' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(message);
  expect(screen.getByRole('alert')).not.toHaveTextContent('STALE_VERSION');
  expect(screen.getByLabelText('Hesap durumu')).toHaveValue('false');
  const [path, options] = fetch.mock.calls.find(([, options]) => options?.method === 'PATCH')!;
  expect(path).toBe('/api/admin/users/2');
  expect(options!.headers).toMatchObject({ 'If-Match': '"3"' });
  expect(JSON.parse(options!.body as string)).toEqual({ name: technician.name, role: 'TECHNICIAN', active: false });
  await userEvent.click(screen.getByRole('button', { name: 'Listeyi yenile' }));
  await waitFor(() => expect(screen.queryByRole('form')).not.toBeInTheDocument());
});

it('retains customer ownership and prevents changing a customer into a provider', async () => {
  const customer = { ...technician, role: 'CUSTOMER', customer_id: 8 };
  vi.stubGlobal('fetch', vi.fn(async () => ok({ ...directory, users: [customer] })));
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Can Teknisyen hesabını düzenle' }));
  expect(screen.getByLabelText('Rol')).toBeDisabled();
  expect(screen.getByLabelText('Müşteri kurumu')).toHaveValue('8');
  expect(screen.getByLabelText('Müşteri kurumu')).toBeDisabled();
});

it.each([true, false])('handles the server self-update sign-in requirement (%s)', async (requires_sign_in) => {
  const onIdentityChange = vi.fn();
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options?: RequestInit) => options?.method === 'PATCH'
    ? ok({ ...account, name: 'Ayşe Yeni', requires_sign_in }) : ok({ ...directory, active_administrators: 2 })));
  render(<UserManagement currentUserId={1} onIdentityChange={onIdentityChange} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Ayşe Yönetici hesabını düzenle' }));
  const name = screen.getByLabelText('Ad soyad');
  await userEvent.clear(name); await userEvent.type(name, 'Ayşe Yeni');
  if (requires_sign_in) await userEvent.selectOptions(screen.getByLabelText('Rol'), 'SERVICE_MANAGER');
  await userEvent.click(screen.getByRole('button', { name: 'Kaydet' }));
  await waitFor(() => expect(onIdentityChange).toHaveBeenCalledWith('Ayşe Yeni', requires_sign_in));
});

it('shows a server validation conflict without clearing form values', async () => {
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options?: RequestInit) => options?.method === 'PATCH'
    ? { ok: false, status: 409, json: async () => ({ detail: 'Son etkin yönetici devre dışı bırakılamaz.' }) } : ok(directory)));
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Can Teknisyen hesabını düzenle' }));
  await userEvent.click(screen.getByRole('button', { name: 'Kaydet' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Son etkin yönetici devre dışı bırakılamaz.');
  expect(screen.getByLabelText('Ad soyad')).toHaveValue(technician.name);
});

it('recovers from a directory authorization error with an explicit retry', async () => {
  const fetch = vi.fn().mockResolvedValueOnce({ ok: false, status: 403, json: async () => ({ detail: 'Bu işlem için yetkiniz bulunmuyor.' }) }).mockResolvedValue(ok(directory));
  vi.stubGlobal('fetch', fetch);
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Bu işlem için yetkiniz bulunmuyor.');
  await userEvent.click(screen.getByRole('button', { name: 'Listeyi yenile' }));
  expect(await screen.findByText('can@example.test')).toBeVisible();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(3);
});

it('shows expired-session errors in Turkish', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 401, json: async () => ({ detail: 'Sign in to continue.' }) })));
  render(<UserManagement currentUserId={1} onIdentityChange={vi.fn()} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Oturumunuz sona erdi. Yeniden giriş yapın.');
});
