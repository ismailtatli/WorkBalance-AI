import {afterEach, expect, it, vi} from 'vitest';
import {cleanup, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Replanning from './Replanning';
import VisitDetail from './ServiceVisit';

afterEach(() => {cleanup(); vi.unstubAllGlobals();});
const visit = {id: 7, version: 4, status: 'SCHEDULED', machine: 'CNC', summary: 'Synthetic', technician: 'Eski teknisyen',
  site: 'Tesis', site_timezone: 'Europe/Istanbul', events: [], booking: {id: 8, status: 'CONFIRMED', starts_at: '2026-12-14T07:00:00Z', ends_at: '2026-12-14T08:00:00Z'},
  work_order: {id: 2, version: 6, reference: 'WO-2', status: 'SCHEDULED', appointment_start: '2026-12-14T07:00:00Z', appointment_end: '2026-12-14T11:00:00Z', checklist: []}};
const proposal = {run_id: 3, visit_version: 4, work_order_version: 6, solver_status: 'OPTIMAL', fallback_used: false,
  options: [{id: 11, selected: true, technician: 'Yeni teknisyen', starts_at: '2026-12-14T07:00:00Z', ends_at: '2026-12-14T08:00:00Z'},
    {id: 12, selected: false, technician: 'Başka teknisyen', starts_at: '2026-12-14T08:00:00Z', ends_at: '2026-12-14T09:00:00Z'}]};
const ok = (value: unknown) => ({ok: true, status: 200, json: async () => value});

it('requests proposals with both displayed versions and does not change the booking on preview', async () => {
  const fetch = vi.fn(async () => ok(proposal)); vi.stubGlobal('fetch', fetch);
  const onChange = vi.fn(); render(<Replanning visit={visit} onChange={onChange} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  expect(await screen.findByLabelText('Alternatif teknisyen ve zaman')).toHaveValue('11');
  const [path, options] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(path).toBe('/api/visits/7/replanning-options');
  expect(options.headers).toMatchObject({'If-Match': '"4"'});
  expect(JSON.parse(options.body as string)).toEqual({work_order_version: 6, appointment_start: '2026-12-14T07:00:00.000Z', appointment_end: '2026-12-14T11:00:00.000Z'});
  expect(onChange).not.toHaveBeenCalled();
});

it('confirms the selected alternative explicitly and opens the returned replacement visit', async () => {
  const changed = {...visit, id: 9, version: 1, technician: 'Başka teknisyen'};
  const fetch = vi.fn(async (url: string) => ok(url.endsWith('/replace') ? changed : proposal)); vi.stubGlobal('fetch', fetch);
  const onChange = vi.fn(); render(<Replanning visit={visit} onChange={onChange} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  await userEvent.selectOptions(await screen.findByLabelText('Alternatif teknisyen ve zaman'), '12');
  await userEvent.type(screen.getByLabelText('Atama değişikliği gerekçesi'), 'Müşteri için alternatif saat seçildi.');
  await userEvent.click(screen.getByRole('button', {name: 'Yeni atamayı onayla'}));
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(changed));
  const [path, options] = fetch.mock.calls[1] as unknown as [string, RequestInit];
  expect(path).toBe('/api/visits/7/replace');
  expect(options.headers).toMatchObject({'If-Match': '"4"'});
  expect(JSON.parse(options.body as string)).toEqual({candidate_id: 12, work_order_version: 6, note: 'Müşteri için alternatif saat seçildi.'});
});

it('retains the original selection and reason after a 409 without advancing the visit', async () => {
  const message = 'Atama değiştirilemedi. Teknisyen izinli.';
  vi.stubGlobal('fetch', vi.fn(async (url: string) => url.endsWith('/replace')
    ? {ok: false, status: 409, json: async () => ({detail: {reason: 'REPLANNING_CONFLICT', message}})} : ok(proposal)));
  const onChange = vi.fn(); render(<Replanning visit={visit} onChange={onChange} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  await screen.findByLabelText('Alternatif teknisyen ve zaman');
  await userEvent.type(screen.getByLabelText('Atama değişikliği gerekçesi'), 'İş yükü nedeniyle değişiklik.');
  await userEvent.click(screen.getByRole('button', {name: 'Yeni atamayı onayla'}));
  expect(await screen.findByRole('alert')).toHaveTextContent(message);
  expect(screen.getByRole('alert')).not.toHaveTextContent('REPLANNING_CONFLICT');
  expect(screen.getByLabelText('Atama değişikliği gerekçesi')).toHaveValue('İş yükü nedeniyle değişiklik.');
  expect(onChange).not.toHaveBeenCalled();
});

it('invalidates old choices when the planning window changes', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ok(proposal)));
  render(<Replanning visit={visit} onChange={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  await screen.findByLabelText('Alternatif teknisyen ve zaman');
  await userEvent.clear(screen.getByLabelText('Yeni planlama başlangıcı'));
  expect(screen.queryByLabelText('Alternatif teknisyen ve zaman')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', {name: 'Yeni atamayı onayla'})).not.toBeInTheDocument();
});

it('shows an empty proposal without offering a destructive action', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ok({...proposal, options: []})));
  const onChange = vi.fn(); render(<Replanning visit={visit} onChange={onChange} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  expect(await screen.findByRole('status')).toHaveTextContent('Mevcut rezervasyon korunuyor');
  expect(screen.queryByRole('button', {name: 'Yeni atamayı onayla'})).not.toBeInTheDocument();
  expect(onChange).not.toHaveBeenCalled();
});

it('distinguishes a fallback from a proven optimal recommendation', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ok({...proposal, fallback_used: true, solver_status: 'FEASIBLE'})));
  render(<Replanning visit={visit} onChange={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  expect(await screen.findByText(/optimal sonucu doğrulayamadı/)).toBeVisible();
});

it('validates the reason in Turkish before replacement', async () => {
  const fetch = vi.fn(async () => ok(proposal)); vi.stubGlobal('fetch', fetch);
  render(<Replanning visit={visit} onChange={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', {name: 'Uygun alternatifleri hesapla'}));
  await screen.findByLabelText('Alternatif teknisyen ve zaman');
  await userEvent.click(screen.getByRole('button', {name: 'Yeni atamayı onayla'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('en az 10 karakterlik gerekçe');
  expect(fetch).toHaveBeenCalledTimes(1);
});

it.each([[false, 'SCHEDULED'], [true, 'TRAVELING'], [true, 'VERIFIED']])('hides replanning from technicians or started visits (%s, %s)', (staff, status) => {
  render(<VisitDetail initial={{...visit, status}} staff={staff as boolean} onChange={vi.fn()} onFollowup={vi.fn()} />);
  expect(screen.queryByRole('region', {name: 'Güvenli atama değişikliği'})).not.toBeInTheDocument();
});

it('offers the workflow to staff only for a confirmed unstarted visit', () => {
  render(<VisitDetail initial={visit} staff onChange={vi.fn()} onFollowup={vi.fn()} />);
  expect(screen.getByRole('region', {name: 'Güvenli atama değişikliği'})).toBeInTheDocument();
});
