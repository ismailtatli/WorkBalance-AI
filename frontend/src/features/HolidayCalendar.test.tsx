import {afterEach, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import HolidayCalendar from './HolidayCalendar';
import Configuration from './DispatchConfiguration';
import {calendarTime} from './fieldTime';

afterEach(() => {cleanup(); vi.unstubAllGlobals();});
const calendar = {id: 1, version: 3, holidays: ['2026-12-25']};
const ok = (value: unknown) => ({ok: true, status: 200, json: async () => value});

it('loads configured holidays and saves them with the displayed version', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => ok(options?.method ? {...calendar, version: 4, holidays: ['2026-12-25','2026-12-26']} : calendar));
  vi.stubGlobal('fetch', fetch);
  const onSaved = vi.fn(); render(<HolidayCalendar onSaved={onSaved} />);
  const dates = await screen.findByLabelText('Tatil tarihleri (YYYY-AA-GG)');
  expect(dates).toHaveValue('2026-12-25');
  await userEvent.type(dates, '\n2026-12-26');
  await userEvent.click(screen.getByRole('button', {name: 'Tatil takvimini kaydet'}));
  await waitFor(() => expect(onSaved).toHaveBeenCalled());
  const [path, options] = fetch.mock.calls[1];
  expect(path).toBe('/api/scheduling/calendar');
  expect(options!.headers).toMatchObject({'If-Match': '"3"'});
  expect(JSON.parse(options!.body as string)).toEqual({holidays: ['2026-12-25','2026-12-26']});
});

it('preserves a stale holiday edit until the manager explicitly refreshes', async () => {
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options?: RequestInit) => options?.method
    ? {ok: false, status: 409, json: async () => ({detail: {reason: 'STALE_VERSION', message: 'Kayıt değişmiş. Yeniden değerlendirin.'}})} : ok(calendar)));
  const onSaved = vi.fn(); render(<HolidayCalendar onSaved={onSaved} />);
  const dates = await screen.findByLabelText('Tatil tarihleri (YYYY-AA-GG)');
  await userEvent.type(dates, '\n2026-12-26');
  await userEvent.click(screen.getByRole('button', {name: 'Tatil takvimini kaydet'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Kayıt değişmiş. Yeniden değerlendirin.');
  expect(dates).toHaveValue('2026-12-25\n2026-12-26');
  expect(onSaved).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button', {name: 'Takvimi yenile'}));
  await waitFor(() => expect(dates).toHaveValue('2026-12-25'));
});

it('surfaces Turkish date validation without losing the entered dates', async () => {
  vi.stubGlobal('fetch', vi.fn(async (_url: string, options?: RequestInit) => options?.method
    ? {ok: false, status: 422, json: async () => ({detail: 'Tarihleri YYYY-AA-GG biçiminde girin.'})} : ok(calendar)));
  render(<HolidayCalendar onSaved={vi.fn()} />);
  const dates = await screen.findByLabelText('Tatil tarihleri (YYYY-AA-GG)');
  await userEvent.clear(dates); await userEvent.type(dates, '2026-02-30');
  await userEvent.click(screen.getByRole('button', {name: 'Tatil takvimini kaydet'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('YYYY-AA-GG');
  expect(dates).toHaveValue('2026-02-30');
});

it('permits removing all configured holidays through a versioned save', async () => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => ok(options?.method ? {...calendar, holidays: [], version: 4} : calendar));
  vi.stubGlobal('fetch', fetch);
  const onSaved = vi.fn(); render(<HolidayCalendar onSaved={onSaved} />);
  await userEvent.clear(await screen.findByLabelText('Tatil tarihleri (YYYY-AA-GG)'));
  await userEvent.click(screen.getByRole('button', {name: 'Tatil takvimini kaydet'}));
  await waitFor(() => expect(onSaved).toHaveBeenCalled());
  expect(JSON.parse(fetch.mock.calls[1][1]!.body as string)).toEqual({holidays: []});
});

it('sends overnight hours and explicit holiday dates in the versioned profile update', async () => {
  const fetch = vi.fn(async () => ok({})); vi.stubGlobal('fetch', fetch);
  const onSave = vi.fn();
  render(<Configuration kind="profile" record={{id: 2, version: 7, base_location: 'BASE', service_region: 'TEST', timezone: 'Europe/Istanbul', active: true,
    work_hours: {'0': ['08:00','17:00']}, holiday_work_dates: ['2026-12-25']}} data={{}} onSave={onSave} />);
  fireEvent.change(screen.getByLabelText('Pazartesi başlangıç'), {target: {value: '22:00'}});
  fireEvent.change(screen.getByLabelText('Pazartesi bitiş'), {target: {value: '06:00'}});
  await userEvent.type(screen.getByLabelText('Tatil çalışma onayı tarihleri (YYYY-AA-GG)'), '\n2026-12-26');
  await userEvent.click(screen.getByRole('button', {name: 'Çalışma profilini kaydet'}));
  await waitFor(() => expect(onSave).toHaveBeenCalled());
  const [path, options] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(path).toBe('/api/technicians/2');
  expect(options.headers).toMatchObject({'If-Match': '"7"'});
  expect(JSON.parse(options.body as string)).toMatchObject({work_hours: {'0':['22:00','06:00']}, holiday_work_dates: ['2026-12-25','2026-12-26']});
  expect(screen.getByText(/Tarih onayı tek başına/)).toBeVisible();
});

it('keeps overlapping-shift errors visible and preserves edited hours', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ok: false, status: 422, json: async () => ({detail: 'Haftalık vardiyalar çakışamaz.'})})));
  render(<Configuration kind="profile" record={{id: 2, version: 7, base_location: 'BASE', service_region: 'TEST', timezone: 'Europe/Istanbul', active: true,
    work_hours: {'0':['22:00','06:00'], '1':['05:00','12:00']}}} data={{}} onSave={vi.fn()} />);
  await userEvent.click(screen.getByRole('button', {name: 'Çalışma profilini kaydet'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Haftalık vardiyalar çakışamaz.');
  expect(screen.getByLabelText('Pazartesi bitiş')).toHaveValue('06:00');
});

it('distinguishes repeated DST local times using UTC offsets', () => {
  const first = calendarTime('2026-11-01T05:30:00Z', 'America/New_York');
  const second = calendarTime('2026-11-01T06:30:00Z', 'America/New_York');
  expect(first).toContain('01:30'); expect(second).toContain('01:30');
  expect(first).toContain('GMT-4'); expect(second).toContain('GMT-5');
});

it.each(['availability','leave'])('preserves both dates for an overnight %s interval', async (kind) => {
  const fetch = vi.fn(async () => ok({})); vi.stubGlobal('fetch', fetch);
  const onSave = vi.fn();
  render(<Configuration kind={kind} record={{id: 2, name: 'Teknisyen', timezone: 'Europe/Istanbul'}} data={{}} onSave={onSave} />);
  fireEvent.change(screen.getByLabelText('Aralık başlangıcı'), {target: {value: '2026-12-14T22:00'}});
  fireEvent.change(screen.getByLabelText('Aralık bitişi'), {target: {value: '2026-12-15T06:00'}});
  if (kind === 'leave') await userEvent.type(screen.getByLabelText('İzin gerekçesi'), 'Gece vardiyası izni.');
  await userEvent.click(screen.getByRole('button', {name: kind === 'leave' ? 'İzni kaydet' : 'Uygunluk aralığını kaydet'}));
  await waitFor(() => expect(onSave).toHaveBeenCalled());
  const [path, options] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(path).toBe(`/api/technicians/2/${kind}`);
  expect(JSON.parse(options.body as string)).toMatchObject({starts_at: '2026-12-14T19:00:00.000Z', ends_at: '2026-12-15T03:00:00.000Z'});
});
