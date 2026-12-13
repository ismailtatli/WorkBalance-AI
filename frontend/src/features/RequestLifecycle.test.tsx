import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import RequestForm from './RequestForm';
import RequestDetail from './RequestDetail';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const template = { id: 4, name: 'Makine formu', version: 2, fields: [
  {key: 'fault', label: 'Arıza kodu', type: 'text', required: true, options: []},
  {key: 'stopped', label: 'Makine durdu mu', type: 'boolean', required: true, options: []},
] };
const machines = [{ id: 2, asset_tag: 'CNC-1', model: 'Model', customer: 'Örnek', active: true }];
const detail = { id: 8, reference: 'SR-8', version: 3, status: 'NEEDS_INFORMATION', machine_id: 2, template_id: 4,
  machine: 'CNC-1', site: 'Tesis', customer: 'Örnek', site_timezone: 'Europe/Istanbul', summary: 'Eski özet', description: 'Eski ayrıntılı açıklama',
  customer_urgency: 'HIGH', service_type: 'REPAIR', contact_name: 'Deniz', contact_email: 'deniz@example.test',
  contact_phone: null, preferred_start: null, preferred_end: null, review_note: 'Arıza kodunu açıklayın.',
  template_snapshot: template, answers: { fault: 'E204', stopped: false }, created_at: '2026-12-13T09:00:00Z', audit: [], work_order: null };
const ok = (value: unknown) => ({ok: true, status: 200, json: async () => value});

it('saves an incomplete customer draft without requiring submission fields', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => ok(options?.method ? {...detail, status: 'DRAFT'} : template));
  vi.stubGlobal('fetch', fetch);
  const onSuccess = vi.fn();
  render(<RequestForm machines={machines} initialMachineId={2} canDraft onSuccess={onSuccess} />);
  await screen.findByLabelText('Talep özeti');
  await userEvent.click(screen.getByRole('button', {name: 'Taslağı kaydet'}));
  await waitFor(() => expect(onSuccess).toHaveBeenCalled());
  const [url, options] = fetch.mock.calls.find(([, options]) => options?.method === 'POST')!;
  expect(url).toBe('/api/requests/drafts');
  expect(JSON.parse(options!.body as string)).toMatchObject({machine_id: 2, template_id: 4, summary: '', answers: {}, service_type: null});
});

it('submits intake fields and a false machine answer without a draft action for staff', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => ok(options?.method ? {...detail, status: 'SUBMITTED'} : template));
  vi.stubGlobal('fetch', fetch);
  const onSuccess = vi.fn();
  render(<RequestForm machines={machines} initialMachineId={2} onSuccess={onSuccess} />);
  await userEvent.type(await screen.findByLabelText('Talep özeti'), 'Yeni arıza');
  await userEvent.type(screen.getByLabelText('Açıklama'), 'Titreşim gözlendi.');
  await userEvent.selectOptions(screen.getByLabelText('Servis türü'), 'REPAIR');
  await userEvent.type(screen.getByLabelText('İletişim kişisi'), 'Deniz');
  await userEvent.type(screen.getByLabelText('İletişim telefonu'), '+90 555 111 22 33');
  await userEvent.type(screen.getByLabelText('Arıza kodu *'), 'E204');
  await userEvent.selectOptions(screen.getByLabelText('Makine durdu mu *'), 'false');
  expect(screen.queryByRole('button', {name: 'Taslağı kaydet'})).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', {name: 'Talebi gönder'}));
  await waitFor(() => expect(onSuccess).toHaveBeenCalled());
  const [url, options] = fetch.mock.calls.find(([, options]) => options?.method === 'POST')!;
  expect(url).toBe('/api/requests');
  expect(JSON.parse(options!.body as string)).toMatchObject({ service_type: 'REPAIR', contact_phone: '+90 555 111 22 33', answers: {fault: 'E204', stopped: false} });
});

it('retains the pinned form and submits using the saved version', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => ok({...detail, version: options?.method === 'PUT' ? 4 : 5}));
  vi.stubGlobal('fetch', fetch);
  const onSuccess = vi.fn();
  render(<RequestForm machines={[]} initial={detail} onSuccess={onSuccess} />);
  expect(screen.queryByLabelText('Makine')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', {name: 'Yeniden gönder'}));
  await waitFor(() => expect(onSuccess).toHaveBeenCalled());
  expect(fetch.mock.calls).toHaveLength(2);
  expect(fetch.mock.calls[0][0]).toBe('/api/requests/8');
  expect(fetch.mock.calls[0][1]!.headers).toMatchObject({'If-Match': '"3"'});
  expect(fetch.mock.calls[1][0]).toBe('/api/requests/8/submit');
  expect(fetch.mock.calls[1][1]!.headers).toMatchObject({'If-Match': '"4"'});
  expect(JSON.parse(fetch.mock.calls[0][1]!.body as string)).not.toHaveProperty('template_id');
});

it('preserves stale edits and does not attempt submission after a rejected save', async () => {
  const message = 'Kayıt değişmiş. Güncel kaydı yükleyin.';
  const fetch = vi.fn(async () => ({ok: false, status: 409, json: async () => ({detail: {reason: 'STALE_VERSION', message}})}));
  vi.stubGlobal('fetch', fetch);
  const onSuccess = vi.fn();
  render(<RequestForm machines={[]} initial={detail} onSuccess={onSuccess} />);
  await userEvent.type(screen.getByLabelText('Talep özeti'), ' düzeltme');
  await userEvent.click(screen.getByRole('button', {name: 'Yeniden gönder'}));
  expect(await screen.findByRole('alert')).toHaveTextContent(message);
  expect(screen.getByLabelText('Talep özeti')).toHaveValue('Eski özet düzeltme');
  expect(fetch).toHaveBeenCalledTimes(1); expect(onSuccess).not.toHaveBeenCalled();
});

it('uses the committed save version when retrying after failed submission', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => options?.method === 'POST'
    ? {ok: false, status: 422, json: async () => ({detail: 'İletişim bilgilerini tamamlayın.'})} : ok({...detail, version: 4}));
  vi.stubGlobal('fetch', fetch);
  render(<RequestForm machines={[]} initial={detail} onSuccess={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', {name: 'Yeniden gönder'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('İletişim bilgilerini tamamlayın.');
  await userEvent.click(screen.getByRole('button', {name: 'Değişiklikleri kaydet'}));
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(3));
  expect(fetch.mock.calls[2][1]!.headers).toMatchObject({'If-Match': '"4"'});
});

it('reviews the displayed request version and retains a stale manager decision', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => options?.method
    ? {ok: false, status: 409, json: async () => ({detail: {reason: 'STALE_VERSION', message: 'Talep değişmiş. Yeniden inceleyin.'}})} : ok({...detail, status: 'SUBMITTED'}));
  vi.stubGlobal('fetch', fetch);
  const refresh = vi.fn();
  render(<RequestDetail id={8} canReview refresh={refresh} />);
  await userEvent.selectOptions(await screen.findByLabelText('Karar'), 'REQUEST_INFORMATION');
  await userEvent.type(screen.getByLabelText('İnceleme gerekçesi'), 'Ölçümleri tamamlayın.');
  await userEvent.click(screen.getByRole('button', {name: 'Kararı kaydet'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Talep değişmiş. Yeniden inceleyin.');
  const [, options] = fetch.mock.calls.find(([, options]) => options?.method)!;
  expect(options!.headers).toMatchObject({'If-Match': '"3"'});
  expect(JSON.parse(options!.body as string).decision).toBe('REQUEST_INFORMATION');
  expect(screen.getByLabelText('İnceleme gerekçesi')).toHaveValue('Ölçümleri tamamlayın.');
  expect(refresh).not.toHaveBeenCalled();
});

it.each([true, false])('shows information requests with the correct editing ownership (staff=%s)', async (staff) => {
  vi.stubGlobal('fetch', vi.fn(async () => ok(detail)));
  render(<RequestDetail id={8} canReview={staff} refresh={vi.fn()} />);
  expect(await screen.findByText('Ek bilgi bekleniyor')).toBeVisible();
  expect(screen.getByText(/Arıza kodunu açıklayın/)).toBeVisible();
  expect(screen.queryByLabelText('Karar')).not.toBeInTheDocument();
  if (!staff) {
    await userEvent.click(screen.getByRole('button', {name: 'Talebi düzenle'}));
    expect(screen.getByLabelText('Arıza kodu *')).toHaveValue('E204');
  } else expect(screen.queryByRole('button', {name: 'Talebi düzenle'})).not.toBeInTheDocument();
});

it('renders legacy missing intake without permitting submitted customer edits', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ok({...detail, status: 'SUBMITTED', service_type: null, contact_email: null, contact_name: null})));
  render(<RequestDetail id={8} canReview={false} refresh={vi.fn()} />);
  expect(await screen.findByText('Eski kayıtta belirtilmemiş')).toBeVisible();
  expect(screen.queryByRole('button', {name: 'Talebi düzenle'})).not.toBeInTheDocument();
});

it('does not submit a half-filled preferred window', async () => {
  const fetch = vi.fn(); vi.stubGlobal('fetch', fetch);
  render(<RequestForm machines={[]} initial={{...detail, preferred_start: '2027-01-15T06:00:00Z'}} onSuccess={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', {name: 'Yeniden gönder'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Tercih edilen başlangıç ve bitişi birlikte girin.');
  expect(fetch).not.toHaveBeenCalled();
});
