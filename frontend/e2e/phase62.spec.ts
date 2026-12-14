import { test, expect, type Page, type Browser, type TestInfo } from '@playwright/test';

test.setTimeout(90_000);

const password = 'Synthetic-Testing-2026!';
async function login(page: Page, email: string) {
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
}
async function context(browser: Browser, page: Page, info: TestInfo) {
  return browser.newContext({baseURL: info.project.use.baseURL, viewport: page.viewportSize(),
    isMobile: info.project.name === 'mobile', hasTouch: info.project.name === 'mobile'});
}
async function response(page: Page, method: string, path: string, action: () => Promise<unknown>, status = 200) {
  const pending = page.waitForResponse(r => r.request().method() === method && new URL(r.url()).pathname === path);
  await action();
  const result = await pending;
  expect(result.status(), await result.text()).toBe(status);
  return result.json();
}
async function saveAccount(page: Page, id: number, status = 200) {
  return response(page, 'PATCH', `/api/admin/users/${id}`, () => page.getByRole('button', {name: 'Kaydet', exact: true}).click(), status);
}
async function openRequest(page: Page, summary: string) {
  await nav(page, 'Servis talepleri');
  await page.getByRole('row').filter({hasText: summary}).getByRole('button', {name: /talebini aç$/}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
}

test('administrator manages identity roles and activation; stale edits and revoked sessions are enforced', async ({page, browser}, info) => {
  const targetContext = await context(browser, page, info), concurrentContext = await context(browser, page, info);
  const target = await targetContext.newPage(), concurrent = await concurrentContext.newPage();
  const name = `Kabul Kullanıcısı ${info.project.name} ${Date.now()}`;
  const email = `phase62-${info.project.name}-${Date.now()}@example.test`;
  try {
    await login(page, 'admin@workbalance.test');
    await nav(page, 'Kullanıcı yönetimi');
    await page.getByRole('button', {name: 'Kullanıcı oluştur', exact: true}).click();
    await page.getByLabel('Ad soyad', {exact: true}).fill(name);
    await page.getByLabel('E-posta', {exact: true}).fill(email);
    await page.getByLabel('İlk giriş parolası').fill(password);
    await expect(page.getByLabel('Rol', {exact: true})).toHaveValue('TECHNICIAN');
    const created = await response(page, 'POST', '/api/admin/users', () => page.getByRole('button', {name: 'Kaydet', exact: true}).click(), 201);
    await login(target, email);
    await expect(target.locator('nav')).toContainText("Takvimim");
    expect((await target.request.get('/api/admin/users')).status()).toBe(403);
    await page.getByRole('button', {name: `${name} hesabını düzenle`}).click();
    await page.getByLabel('Rol', {exact: true}).selectOption('SERVICE_MANAGER');
    const promoted = await saveAccount(page, created.id);
    expect(promoted.sessions_revoked).toBeGreaterThan(0);
    expect((await target.request.get('/api/auth/me')).status()).toBe(401);
    await login(target, email);
    await expect(target.locator('nav')).toContainText("Ziyaret doğrulama");
    await expect(target.locator('nav').getByRole('button', {name: 'Kullanıcı yönetimi', exact: true})).toHaveCount(0);
    expect((await target.request.get('/api/admin/users')).status()).toBe(403);
    // Two genuine administrator pages hold different displayed versions.
    await page.getByRole('button', {name: `${name} hesabını düzenle`}).click();
    await login(concurrent, 'admin@workbalance.test');
    await nav(concurrent, 'Kullanıcı yönetimi');
    await concurrent.getByRole('button', {name: `${name} hesabını düzenle`}).click();
    const updatedName = name + ' Güncel';
    await concurrent.getByLabel('Ad soyad', {exact: true}).fill(updatedName);
    await saveAccount(concurrent, created.id);
    await page.getByLabel('Hesap durumu').selectOption('false');
    await saveAccount(page, created.id, 409);
    await expect(page.getByRole('alert')).toContainText('Kayıt değişmiş');
    expect((await target.request.get('/api/auth/me')).status()).toBe(200);
    await page.getByRole('button', {name: 'Listeyi yenile'}).click();
    await page.getByRole('button', {name: `${updatedName} hesabını düzenle`}).click();
    await page.getByLabel('Hesap durumu').selectOption('false');
    await saveAccount(page, created.id);
    await expect(page.getByRole('row').filter({hasText: email})).toContainText('Devre dışı');
    expect((await target.request.get('/api/auth/me')).status()).toBe(401);
    await target.goto('/');
    await target.getByLabel("E-posta adresi").fill(email);
    await target.getByLabel("Parola", {exact: true}).fill(password);
    await response(target, 'POST', '/api/auth/login', () => target.getByRole('button', {name: "Giriş yap", exact: true}).click(), 401);
    await expect(target.getByRole('alert')).toBeVisible();
    await page.getByRole('button', {name: `${updatedName} hesabını düzenle`}).click();
    await page.getByLabel('Hesap durumu').selectOption('true');
    await saveAccount(page, created.id);
    expect((await target.request.get('/api/auth/me')).status()).toBe(401);
    await login(target, email);
    expect((await (await target.request.get('/api/auth/me')).json()).role).toBe('SERVICE_MANAGER');
  } finally {
    await targetContext.close(); await concurrentContext.close();
  }
});

test('customer draft and information round trip rejects stale review and creates exactly one work order', async ({page: customer, browser}, info) => {
  const managerContext = await context(browser, customer, info), staleContext = await context(browser, customer, info), otherContext = await context(browser, customer, info);
  const manager = await managerContext.newPage(), stale = await staleContext.newPage(), other = await otherContext.newPage();
  const summary = `Taslak kabul ${info.project.name} ${Date.now()}`;
  try {
    await login(customer, 'customer@marmara.test');
    await customer.getByRole('button', {name: 'Yeni servis talebi', exact: true}).click();
    let dialog = customer.getByRole('dialog');
    await dialog.getByLabel('Makine', {exact: true}).selectOption({label: 'CNC-014 · MX-500 CNC · TÜPRAŞ'});
    await dialog.getByLabel('Talep özeti').fill(summary);
    const draft = await response(customer, 'POST', '/api/requests/drafts', () => dialog.getByRole('button', {name: 'Taslağı kaydet'}).click(), 201);
    expect(draft.status).toBe('DRAFT');
    await expect(dialog).toHaveCount(0);
    await login(manager, 'manager@workbalance.test');
    expect((await manager.request.get(`/api/requests/${draft.id}`)).status()).toBe(404);
    await openRequest(customer, summary);
    dialog = customer.getByRole('dialog');
    await dialog.getByRole('button', {name: 'Talebi düzenle', exact: true}).click();
    await dialog.getByLabel('Açıklama', {exact: true}).fill('Sentetik makinede ek ölçüm gerektiren titreşim gözlendi.');
    await dialog.getByLabel('Servis türü').selectOption('REPAIR');
    await dialog.getByLabel('İletişim kişisi').fill('Sentetik Müşteri');
    await dialog.getByLabel('İletişim e-postası').fill('customer@example.test');
    await dialog.getByLabel('Arıza kodu *', {exact: true}).fill('E204');
    await dialog.getByLabel('Makine durmuş durumda *').selectOption('false');
    const submitted = await response(customer, 'POST', `/api/requests/${draft.id}/submit`, () => dialog.getByRole('button', {name: 'Talebi gönder', exact: true}).click());
    expect(submitted.status).toBe('SUBMITTED');
    await expect(dialog.getByText('İnceleme bekliyor', {exact: true})).toBeVisible();
    await openRequest(manager, summary);
    await login(stale, 'manager@workbalance.test');
    await openRequest(stale, summary);
    await manager.getByLabel('Karar', {exact: true}).selectOption('REQUEST_INFORMATION');
    await manager.getByLabel('İnceleme gerekçesi').fill('Titreşim ölçümünü ve hata kodunu ayrıntılandırın.');
    const information = await response(manager, 'POST', `/api/requests/${draft.id}/review`, () => manager.getByRole('button', {name: 'Kararı kaydet'}).click());
    expect(information.status).toBe('NEEDS_INFORMATION'); expect(information.work_order).toBeNull();
    await stale.getByLabel('İnceleme gerekçesi').fill('Eski sayfadan verilen karar uygulanmamalı.');
    await response(stale, 'POST', `/api/requests/${draft.id}/review`, () => stale.getByRole('button', {name: 'Kararı kaydet'}).click(), 409);
    await expect(stale.getByRole('alert')).toContainText('Kayıt değişmiş');
    await customer.getByRole('button', {name: 'Güncel kaydı yükle'}).click();
    await expect(dialog.getByText('Ek bilgi bekleniyor', {exact: true})).toBeVisible();
    await dialog.getByRole('button', {name: 'Talebi düzenle', exact: true}).click();
    await dialog.getByLabel('Arıza kodu *', {exact: true}).fill('E204; titreşim ölçümü 4 mm/s.');
    const resubmitted = await response(customer, 'POST', `/api/requests/${draft.id}/submit`, () => dialog.getByRole('button', {name: 'Yeniden gönder', exact: true}).click());
    expect(resubmitted.status).toBe('SUBMITTED');
    await stale.getByRole('button', {name: 'Güncel kaydı yükle'}).click();
    await expect(stale.getByRole('dialog')).toContainText('E204; titreşim ölçümü 4 mm/s.');
    await stale.getByLabel('Karar', {exact: true}).selectOption('ACCEPT');
    await stale.getByLabel('İnceleme gerekçesi').fill('Güncel ek bilgiler incelendi ve kabul edildi.');
    const accepted = await response(stale, 'POST', `/api/requests/${draft.id}/review`, () => stale.getByRole('button', {name: 'Kararı kaydet'}).click());
    expect(accepted.status).toBe('ACCEPTED');
    await expect(stale.getByRole('dialog').getByText('Kabul edildi', {exact: true})).toBeVisible();
    // Verify retry semantics through the real authenticated browser context.
    const csrf = (await staleContext.cookies()).find(c => c.name === 'wb_csrf')!.value;
    for (const [version, status] of [[accepted.version, 200], [resubmitted.version, 409]]) {
      const retry = await stale.request.post(`/api/requests/${draft.id}/review`, {headers: {'X-CSRF-Token': csrf, 'If-Match': `"${version}"`},
        data: {decision: 'ACCEPT', manager_priority: 'HIGH', note: 'Tekrarlanan kabul yeni iş emri oluşturmamalı.'}});
      expect(retry.status()).toBe(status);
    }
    const orders = await (await stale.request.get('/api/work-orders')).json();
    expect(orders.filter((order: any) => order.request_id === draft.id)).toHaveLength(1);
    const frozen = await (await stale.request.get(`/api/requests/${draft.id}`)).json();
    expect(frozen.work_order.id).toBe(accepted.work_order.id);
    expect(frozen.audit.filter((event: any) => event.action === 'REQUEST_ACCEPTED')).toHaveLength(1);
    expect(frozen.audit.filter((event: any) => event.action === 'WORK_ORDER_CREATED')).toHaveLength(1);
    await login(other, 'customer@aegean.test');
    expect((await other.request.get(`/api/requests/${draft.id}`)).status()).toBe(404);
  } finally {
    await managerContext.close(); await staleContext.close(); await otherContext.close();
  }
});
