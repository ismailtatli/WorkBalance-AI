import {test, expect, type Page, type Browser, type TestInfo} from '@playwright/test';
import {localValue, zonedISO} from '../src/features/fieldTime';

test.setTimeout(120_000);
test.use({actionTimeout: 15_000});
const password = 'Synthetic-Testing-2026!';
const timezone = 'Europe/Istanbul';
async function login(page: Page, email: string) {
  const csrf = (await page.context().cookies()).find(c => c.name === 'wb_csrf')?.value;
  if (csrf) {
    const logout = await page.request.post('/api/auth/logout', {headers: {'X-CSRF-Token': csrf}});
    expect(logout.status()).toBe(204);
  }
  await page.goto('/');
  await page.getByLabel("E-posta adresi").fill(email);
  await page.getByLabel("Parola", {exact: true}).fill(password);
  await page.getByRole('button', {name: "Giriş yap", exact: true}).click();
  await expect(page.locator('nav button[aria-current=page]')).toHaveCount(1);
}
async function nav(page: Page, name: string) {
  const toggle = page.getByRole('button', {name: "Menüyü aç veya kapat"});
  if (await toggle.isVisible()) await toggle.click();
  await page.locator('nav').getByRole('button', {name: new RegExp(`^${name}(?: \\d+)?$`)}).click();
  // Scheduling retains its previous rows during refresh. Open records only
  // after a completed explicit refresh, so their version comes from this view.
  const refresh = page.getByRole('button', {name: "Yenile", exact: true});
  await expect(refresh).toBeEnabled();
  await response(page, 'GET', '/api/visits', () => refresh.click());
  await expect(refresh).toBeEnabled();
}
async function api(page: Page, method: string, path: string, data?: unknown, version?: number) {
  const csrf = (await page.context().cookies()).find(c => c.name === 'wb_csrf')?.value || '';
  const result = await page.request.fetch('/api'+path, {method, data, headers: {'X-CSRF-Token': csrf, ...(version === undefined ? {} : {'If-Match': `"${version}"`})}});
  expect(result.ok(), (await result.text()).slice(0, 1500)).toBeTruthy();
  return result.json();
}
async function response(page: Page, method: string, path: string, action: () => Promise<unknown>, status = 200) {
  const pending = page.waitForResponse(r => r.request().method() === method && new URL(r.url()).pathname === path);
  await action(); const result = await pending;
  expect(result.status(), (await result.text()).slice(0, 1500)).toBe(status);
  return result.json();
}
function nextDate(value: string) {const d = new Date(value+'T12:00:00Z'); d.setUTCDate(d.getUTCDate()+1); return d.toISOString().slice(0,10);}
function businessDays(holidays: string[]) {
  let day = localValue(new Date().toISOString(), timezone).slice(0,10);
  const days: string[] = [];
  while (days.length < 2) {
    const weekday = new Date(day+'T12:00:00Z').getUTCDay();
    if (weekday !== 0 && weekday !== 6 && !holidays.includes(day)) days.push(day);
    day = nextDate(day);
  }
  return days;
}
async function fixture(page: Page, info: TestInfo, overnight: boolean) {
  await login(page, 'admin@workbalance.test');
  const key = `${info.project.name}-${Date.now()}`;
  const calendar = await api(page, 'GET', '/scheduling/calendar');
  const day = businessDays(calendar.holidays)[overnight ? 0 : 1], next = nextDate(day);
  const base = 'B-'+key, location = 'S-'+key, region = 'R-'+key;
  const customer = await api(page, 'POST', '/admin/customers', {name: 'Phase63 '+key});
  const site = await api(page, 'POST', '/admin/sites', {customer_id: customer.id, name: 'Sentetik tesis '+key, address: 'Sentetik önizleme adresi'});
  await api(page, 'PUT', `/sites/${site.id}/location`, {location_code: location, service_region: region, timezone}, site.version);
  const model = await api(page, 'POST', '/admin/models', {name: 'Model '+key, manufacturer: 'Sentetik'});
  const machine = await api(page, 'POST', '/admin/machines', {customer_id: customer.id, site_id: site.id, model_id: model.id, asset_tag: 'P63-'+key, serial_number: 'SYN-'+key});
  const template = await api(page, 'POST', '/admin/templates', {model_id: model.id, name: 'Form '+key, fields: [{key: 'fault', label: 'Arıza kodu', type: 'text', required: true}]});
  const request = await api(page, 'POST', '/requests', {machine_id: machine.id, template_id: template.id, summary: 'Phase63 sentetik servis '+key,
    description: 'Sentetik kabul için kontrollü servis senaryosu.', customer_urgency: 'HIGH', service_type: 'REPAIR', contact_name: 'Sentetik İlgili', contact_email: 'contact@example.test', answers: {fault: 'E63'}});
  const accepted = await api(page, 'POST', `/requests/${request.id}/review`, {decision: 'ACCEPT', manager_priority: 'HIGH', note: 'Sentetik kabul kaydı kontrol edildi.'}, request.version);
  const order = (await api(page, 'GET', '/scheduling/orders')).find((o: any) => o.id === accepted.work_order.id);
  const technicians: any[] = [];
  for (let i = 0; i < (overnight ? 1 : 2); i++) {
    const user = await api(page, 'POST', '/admin/users', {name: `Phase63 Teknisyen ${i} ${key}`, email: `p63-${i}-${key}@example.test`, password, role: 'TECHNICIAN'});
    const tech = await api(page, 'POST', '/technicians', {user_id: user.id, base_location: base, service_region: region, timezone,
      work_hours: Object.fromEntries(Array.from({length: 7}, (_, d) => [String(d), overnight ? ['22:00','06:00'] : ['08:00','17:00']])), active: true});
    const claims = [];
    for (const requirement of order.requirements) claims.push(await api(page, 'PUT', `/technicians/${tech.id}/skills`, {skill_id: requirement.skill_id, level: 4, verified: true,
      certification: 'SYN-'+key, valid_until: new Date(Date.now()+180*86400000).toISOString()}, 0));
    await api(page, 'POST', `/technicians/${tech.id}/availability`, {starts_at: zonedISO(day+(overnight ? 'T22:00' : 'T08:00'), timezone), ends_at: zonedISO((overnight ? next : day)+(overnight ? 'T06:00' : 'T17:00'), timezone)});
    technicians.push({...tech, user, claims});
  }
  const latest = (await api(page, 'GET', '/travel-matrices'))[0];
  const minutes = JSON.parse(JSON.stringify(latest.minutes));
  minutes[base] = {[base]: 0, [location]: 15}; minutes[location] = {[base]: 15, [location]: 0};
  await api(page, 'POST', '/travel-matrices', {version: 'p63-'+key, description: 'Sentetik kabul için yönlü yol süreleri.', minutes});
  return {calendar, order, technicians, day, next, start: day+(overnight ? 'T23:30' : 'T09:00'), end: (overnight ? next : day)+(overnight ? 'T00:30' : 'T12:00')};
}
async function planInBrowser(page: Page, f: Awaited<ReturnType<typeof fixture>>) {
  await nav(page, "Akıllı atama");
  await page.getByRole('row').filter({hasText: f.order.reference}).getByRole('button', {name: "Planla ve otomatik ata"}).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel("Randevu başlangıcı", {exact: true}).fill(f.start);
  await dialog.getByLabel("Randevu bitişi", {exact: true}).fill(f.end);
  const result = await response(page, 'PUT', `/api/work-orders/${f.order.id}/planning`, () => dialog.getByRole('button', {name: "Onayla ve otomatik ata"}).click());
  await expect(page.getByRole('dialog', {name: `Atama çalıştırması #${result.id}`, exact: true})).toBeVisible();
  return result;
}
async function openVisit(page: Page, reference: string) {
  await nav(page, "Ziyaret doğrulama");
  await page.getByRole('row').filter({hasText: reference}).getByRole('button', {name: "Ziyareti aç", exact: true}).click();
  return page.getByRole('dialog');
}
async function extraContext(browser: Browser, page: Page, info: TestInfo) {
  return browser.newContext({baseURL: info.project.use.baseURL, viewport: page.viewportSize(), isMobile: info.project.name === 'mobile', hasTouch: info.project.name === 'mobile'});
}

test('safe reassignment preserves the original on conflict and retains booking history', async ({page, browser}, info) => {
  const f = await fixture(page, info, false);
  await login(page, 'manager@workbalance.test');
  const booked = await planInBrowser(page, f);
  expect(booked.bookings).toHaveLength(1);
  await page.getByRole('button', {name: "Pencereyi kapat", exact: true}).click();
  const original = (await api(page, 'GET', '/visits')).find((v: any) => v.work_order.id === f.order.id);
  const other = f.technicians.find(t => t.id !== original.booking.technician_id)!;
  const dialog = await openVisit(page, f.order.reference);
  const section = dialog.getByRole('region', {name: 'Güvenli atama değişikliği'});
  const proposed = await response(page, 'POST', `/api/visits/${original.id}/replanning-options`, () => section.getByRole('button', {name: 'Uygun alternatifleri hesapla'}).click());
  await section.getByLabel('Alternatif teknisyen ve zaman').selectOption(String(proposed.options.find((c: any) => c.technician_id === other.id).id));
  await section.getByLabel('Atama değişikliği gerekçesi').fill('Uygun alternatif teknisyen için kontrollü değişiklik.');
  const claim = other.claims[0];
  const changedClaim = await api(page, 'PUT', `/technicians/${other.id}/skills`, {skill_id: claim.skill_id, level: 4, verified: false, certification: claim.certification, valid_until: claim.valid_until}, claim.version);
  await response(page, 'POST', `/api/visits/${original.id}/replace`, () => section.getByRole('button', {name: 'Yeni atamayı onayla'}).click(), 409);
  await expect(section.getByRole('alert')).toContainText('kaynaklar değişmiş');
  const unchanged = await api(page, 'GET', `/visits/${original.id}`);
  expect(unchanged.booking).toEqual(original.booking); expect(unchanged.status).toBe('SCHEDULED');
  expect(unchanged.events.some((e: any) => e.action === 'BOOKING_REPLACED')).toBe(false);
  await api(page, 'PUT', `/technicians/${other.id}/skills`, {skill_id: claim.skill_id, level: 4, verified: true, certification: claim.certification, valid_until: claim.valid_until}, changedClaim.version);
  const fresh = await response(page, 'POST', `/api/visits/${original.id}/replanning-options`, () => section.getByRole('button', {name: 'Uygun alternatifleri hesapla'}).click());
  const candidate = fresh.options.find((c: any) => c.technician_id === other.id);
  await section.getByLabel('Alternatif teknisyen ve zaman').selectOption(String(candidate.id));
  const replacement = await response(page, 'POST', `/api/visits/${original.id}/replace`, () => section.getByRole('button', {name: 'Yeni atamayı onayla'}).click());
  expect(replacement.booking.technician_id).toBe(other.id);
  await expect(dialog).toContainText(other.user.name);
  const history = await api(page, 'GET', `/visits/${original.id}`);
  expect(history.status).toBe('CANCELLED'); expect(history.booking.starts_at).toBe(original.booking.starts_at);
  expect(history.events.filter((e: any) => e.action === 'BOOKING_REPLACED')).toHaveLength(1);
  const replay = await api(page, 'POST', `/visits/${original.id}/replace`, {candidate_id: candidate.id, work_order_version: fresh.work_order_version, note: 'Uygun alternatif teknisyen için kontrollü değişiklik.'}, fresh.visit_version);
  expect(replay.id).toBe(replacement.id);
  const timeline = await api(page, 'GET', `/work-order-timeline/${f.order.id}`);
  expect(timeline.appointments).toHaveLength(2);
  expect(timeline.appointments.filter((a: any) => a.booking_status === 'CONFIRMED')).toHaveLength(1);
  const context = await extraContext(browser, page, info);
  try {
    const former = await context.newPage();
    await login(former, f.technicians.find(t => t.id === original.booking.technician_id)!.user.email);
    expect((await former.request.get(`/api/visits/${replacement.id}`)).status()).toBe(404);
    const csrf = (await context.cookies()).find(c => c.name === 'wb_csrf')!.value;
    expect((await former.request.post(`/api/visits/${original.id}/replanning-options`, {data: {work_order_version: fresh.work_order_version}, headers: {'X-CSRF-Token': csrf, 'If-Match': `"${fresh.visit_version}"`}})).status()).toBe(403);
  } finally {await context.close();}
});

async function approve(page: Page, technician: any, dates: string[]) {
  await nav(page, "Beceriler ve sertifikalar");
  await page.locator('article.technician-record').filter({hasText: technician.user.name}).getByRole('button', {name: "Profili düzenle", exact: true}).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Tatil çalışma onayı tarihleri (YYYY-AA-GG)').fill(dates.join('\n'));
  await response(page, 'PUT', `/api/technicians/${technician.id}`, () => dialog.getByRole('button', {name: 'Çalışma profilini kaydet'}).click());
  await expect(dialog).toHaveCount(0);
}

test('overnight holiday booking requires explicit permission and preserves departure evidence', async ({page, browser}, info) => {
  const f = await fixture(page, info, true);
  await login(page, 'manager@workbalance.test');
  const technician = f.technicians[0];
  const context = await extraContext(browser, page, info);
  try {
    await nav(page, "Uygunluk");
    await page.getByLabel('Tatil tarihleri (YYYY-AA-GG)').fill([...new Set([...f.calendar.holidays, f.next])].join('\n'));
    await response(page, 'PUT', '/api/scheduling/calendar', () => page.getByRole('button', {name: 'Tatil takvimini kaydet'}).click());
    const denied = await planInBrowser(page, f);
    expect(denied.bookings).toHaveLength(0);
    expect(denied.candidates.find((c: any) => c.technician_id === technician.id).exclusion_reasons).toContain('HOLIDAY_WORK_NOT_AUTHORIZED');
    const runDialog = page.getByRole('dialog');
    for (let i = 0; i < Math.ceil(denied.candidates.length / 20); i++) {
      if (await runDialog.getByText(technician.user.name, {exact: true}).isVisible()) break;
      await runDialog.getByRole('button', {name: "Sonraki", exact: true}).click();
    }
    await expect(runDialog.getByText(technician.user.name, {exact: true})).toBeVisible();
    await expect(page.getByRole('dialog')).toContainText('Servis veya yol aralığındaki tatil tarihi için açık çalışma onayı yok.');
    await page.getByRole('button', {name: "Pencereyi kapat", exact: true}).click();
    await approve(page, technician, [f.next]);
    const booked = await planInBrowser(page, f);
    expect(booked.bookings).toHaveLength(1);
    const booking = booked.bookings[0];
    expect(localValue(booking.starts_at, timezone).slice(0,10)).toBe(f.day);
    expect(localValue(booking.ends_at, timezone).slice(0,10)).toBe(f.next);
    await page.getByRole('button', {name: "Pencereyi kapat", exact: true}).click();
    const visit = (await api(page, 'GET', '/visits')).find((v: any) => v.booking.id === booking.id);
    await approve(page, technician, []);
    const tech = await context.newPage();
    await login(tech, technician.user.email);
    await tech.getByRole('row').filter({hasText: f.order.reference}).getByRole('button', {name: "Ziyareti aç", exact: true}).click();
    await response(tech, 'POST', `/api/visits/${visit.id}/transition`, () => tech.getByRole('button', {name: "Yola çık", exact: true}).click(), 409);
    await expect(tech.getByRole('alert')).toContainText('tatil');
    expect((await api(page, 'GET', `/visits/${visit.id}`)).booking.status).toBe('CONFIRMED');
    await approve(page, technician, [f.next]);
    const started = await response(tech, 'POST', `/api/visits/${visit.id}/transition`, () => tech.getByRole('button', {name: "Yola çık", exact: true}).click());
    expect(started.status).toBe('TRAVELING');
    await expect(tech.getByRole('region', {name: 'Güvenli atama değişikliği'})).toHaveCount(0);
    const evidence = started.events.find((e: any) => e.action === 'VISIT_TRAVELING').details.operational_evidence;
    expect(evidence.holiday_dates).toContain(f.next); expect(evidence.holiday_work_dates).toContain(f.next);
    const current = await api(page, 'GET', '/scheduling/calendar');
    await api(page, 'PUT', '/scheduling/calendar', {holidays: f.calendar.holidays}, current.version);
    const preserved = await api(page, 'GET', `/visits/${visit.id}`);
    expect(preserved.events.find((e: any) => e.action === 'VISIT_TRAVELING').details.operational_evidence).toEqual(evidence);
    expect((await tech.request.get('/api/scheduling/calendar')).status()).toBe(403);
    expect((await page.request.post(`/api/visits/${visit.id}/replanning-options`, {data: {work_order_version: preserved.work_order.version}, headers: {'X-CSRF-Token': (await page.context().cookies()).find(c => c.name === 'wb_csrf')!.value, 'If-Match': `"${preserved.version}"`}})).status()).toBe(409);
  } finally {
    const current = await api(page, 'GET', '/scheduling/calendar');
    if (JSON.stringify(current.holidays) !== JSON.stringify(f.calendar.holidays)) await api(page, 'PUT', '/scheduling/calendar', {holidays: f.calendar.holidays}, current.version);
    await context.close();
  }
});
