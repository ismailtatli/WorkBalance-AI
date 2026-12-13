import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import VisitDetail from './ServiceVisit';
import Configuration from './DispatchConfiguration';
import { sendVersioned } from '../api';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const message = 'Kayıt değişmiş. Sayfayı yenileyip kararınızı yeniden değerlendirin.';

it.each([true, false])('sends the displayed visit version and preserves the form on a stale decision (staff=%s)', async (staff) => {
  const fetch = vi.fn(async () => ({ ok: false, status: 409,
    json: async () => ({ detail: { reason: 'STALE_VERSION', message } }) }));
  vi.stubGlobal('fetch', fetch);
  const onChange = vi.fn();
  render(<VisitDetail staff={staff} onChange={onChange} onFollowup={vi.fn()} initial={{
    id: 3, version: 7, status: staff ? 'SUBMITTED' : 'SCHEDULED', machine: 'TEST',
    summary: 'Test visit', technician: 'Test technician', site: 'Test site', events: [],
    booking: { id: 2, starts_at: '2026-12-14T08:00:00Z', ends_at: '2026-12-14T09:00:00Z' },
    work_order: { reference: 'WO-TEST', status: staff ? 'AWAITING_REVIEW' : 'SCHEDULED', checklist: [] },
  }} />);
  if (staff) await userEvent.type(screen.getByLabelText('Verification reason'), 'Reviewed the displayed evidence.');
  await userEvent.click(screen.getByRole('button', { name: staff ? 'Record verification' : 'Start travel' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(message);
  expect(fetch).toHaveBeenCalledTimes(1);
  const [path, options] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(path).toBe(`/api/visits/3/${staff ? 'verify' : 'transition'}`);
  expect(options.headers).toMatchObject({ 'If-Match': '"7"' });
  expect(onChange).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: staff ? 'Record verification' : 'Start travel' })).toBeEnabled();
});

it.each(['profile', 'certificate', 'locations'])('protects the displayed %s edit', async (kind) => {
  const fetch = vi.fn(async () => ({ ok: false, status: 409,
    json: async () => ({ detail: { reason: 'STALE_VERSION', message } }) }));
  vi.stubGlobal('fetch', fetch);
  const onSave = vi.fn();
  render(<Configuration kind={kind} onSave={onSave}
    record={{ id: 2, version: 4, name: 'Technician', base_location: 'BASE', service_region: 'TEST',
      timezone: 'Europe/Istanbul', active: true, work_hours: { '0': ['08:00', '17:00'] },
      skills: [{ skill_id: 1, version: 3, level: 4, verified_by: 2, certification: 'CERT', valid_until: '2027-01-01T00:00:00Z' }] }}
    data={{ skills: [{ id: 1, name: 'Skill' }], sites: [{ id: 8, version: 9, name: 'Site',
      location_code: 'SITE', service_region: 'TEST', timezone: 'Europe/Istanbul' }] }} />);
  await userEvent.click(screen.getByRole('button', { name: kind === 'profile' ? 'Çalışma profilini kaydet' : 'Save configuration' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(message);
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
  const [, options] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(options.headers).toMatchObject({ 'If-Match': `"${kind === 'profile' ? 4 : kind === 'certificate' ? 3 : 9}"` });
  expect(onSave).not.toHaveBeenCalled();
});

it('uses an explicit absent-record precondition and refuses missing UI versions', () => {
  expect(sendVersioned('PUT', {}, 0).headers).toEqual({ 'If-Match': '"0"' });
  expect(() => sendVersioned('PUT', {}, undefined as unknown as number)).toThrow('Sürüm bilgisi eksik');
});

it('shows a Turkish operational conflict without advancing the visit', async () => {
  const explanation = 'Ziyaret başlatılamıyor: Gerekli yönde yol süresi tanımlı değil. Servis yöneticisine başvurun.';
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 409,
    json: async () => ({ detail: { reason: 'RESOURCE_FEASIBILITY_CHANGED', reasons: ['MISSING_TRAVEL_DATA'], message: explanation } }) })));
  const onChange = vi.fn();
  render(<VisitDetail staff={false} onChange={onChange} onFollowup={vi.fn()} initial={{
    id: 3, version: 7, status: 'SCHEDULED', machine: 'TEST', summary: 'Test visit',
    technician: 'Technician', site: 'Site', events: [{ id: 1, actor_id: 2,
      action: 'RESOURCE_FEASIBILITY_CHANGED', created_at: '2026-12-14T08:00:00Z',
      details: { reason: 'Kaynak değişikliği sonrası inceleme gerekli.' } }], booking: { id: 2 },
    work_order: { reference: 'WO-TEST', status: 'SCHEDULED', checklist: [] },
  }} />);
  await userEvent.click(screen.getByRole('button', { name: 'Start travel' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(explanation);
  expect(screen.getByRole('alert')).not.toHaveTextContent('RESOURCE_FEASIBILITY_CHANGED');
  expect(screen.getByText('Kaynak uygunluğu değişti')).toBeInTheDocument();
  expect(screen.getByText('Kaynak değişikliği sonrası inceleme gerekli.')).toBeInTheDocument();
  expect(onChange).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Start travel' })).toBeEnabled();
});
