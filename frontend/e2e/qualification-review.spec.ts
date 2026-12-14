import { test, expect, type Page } from '@playwright/test';

async function login(page: Page, email: string) {
  await page.goto('/');
  await page.getByLabel("E-posta adresi").fill(email);
  await page.getByLabel("Parola", { exact: true }).fill('Synthetic-Testing-2026!');
  await page.getByRole('button', { name: "Giriş yap", exact: true }).click();
  await expect(page.locator('nav button[aria-current=page]')).toHaveCount(1);
}

async function nav(page: Page, name: string) {
  const toggle = page.getByRole('button', { name: "Menüyü aç veya kapat" });
  if (await toggle.isVisible()) await toggle.click();
  await page.locator('nav').getByRole('button', { name, exact: true }).click();
}

test('revocation is visible to managers and blocks assigned technician departure', async ({ browser, page: manager }, info) => {
  const managerContext = manager.context();
  const techContext = await browser.newContext({ baseURL: info.project.use.baseURL,
    viewport: manager.viewportSize(), isMobile: info.project.name === 'mobile', hasTouch: info.project.name === 'mobile' });
  const tech = await techContext.newPage();
  await login(tech, 'technician@workbalance.test');
  const profiles = await (await tech.request.get('/api/technicians')).json();
  const profile = profiles[0];
  await login(manager, 'manager@workbalance.test');
  const visits = await (await manager.request.get('/api/visits')).json();
  const visit = visits.find((v: any) => v.status === 'SCHEDULED' && v.booking.technician_id === profile.id);
  expect(visit).toBeTruthy();
  const orders = await (await manager.request.get('/api/scheduling/orders')).json();
  const requirement = orders.find((o: any) => o.id === visit.work_order.id).requirements[0];
  const skill = profile.skills.find((s: any) => s.skill_id === requirement.skill_id);
  const csrf = (await managerContext.cookies()).find(c => c.name === 'wb_csrf')!.value;
  let changedVersion = skill.version;
  let profileVersion: number | undefined;
  const originalProfile = { base_location: profile.base_location, service_region: profile.service_region,
    timezone: profile.timezone, work_hours: profile.work_hours, active: profile.active };
  try {
    const changed = await manager.request.put(`/api/technicians/${profile.id}/skills`, {
      headers: { 'X-CSRF-Token': csrf, 'If-Match': `"${skill.version}"` },
      data: { skill_id: skill.skill_id, level: skill.level, verified: false,
        certification: skill.certification, valid_until: skill.valid_until },
    });
    expect(changed.ok(), await changed.text()).toBeTruthy();
    const changedSkill = await changed.json();
    changedVersion = changedSkill.version;
    expect(changedSkill.affected_bookings.some((b: any) => b.booking_id === visit.booking.id)).toBe(true);
    await nav(manager, "Planlama istisnaları");
    const review = manager.getByRole('region', { name: "Yeterlilik incelemesi" });
    await expect(review).toBeVisible();
    const row = review.getByRole('row').filter({ hasText: visit.work_order.reference });
    await expect(row).toContainText('Zorunlu beceri doğrulanmamış.');
    await row.getByRole('button', { name: "Rezervasyonu incele" }).click();
    await expect(manager.getByRole('dialog')).toContainText(visit.work_order.reference);
    await expect(manager.getByRole('button', { name: "Rezervasyonu iptal et ve takip iste" })).toBeVisible();
    await nav(tech, "Takvimim");
    const assigned = tech.getByRole('row').filter({ hasText: visit.work_order.reference }).first();
    await assigned.getByRole('button', { name: "Ziyareti aç", exact: true }).click();
    const blocked = tech.waitForResponse(r => r.url().endsWith(`/visits/${visit.id}/transition`));
    await tech.getByRole('button', { name: "Yola çık", exact: true }).click();
    const rejection = await blocked;
    expect(rejection.status()).toBe(409);
    expect((await rejection.json()).detail.reasons).toContain('UNVERIFIED_SKILL');
    await expect(tech.getByRole('alert')).toContainText('Zorunlu beceri doğrulanmamış.');
    const current = await (await tech.request.get(`/api/visits/${visit.id}`)).json();
    expect(current.status).toBe('SCHEDULED');
    expect(current.booking.status).toBe('CONFIRMED');

    const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const day = weekdays.indexOf(new Intl.DateTimeFormat('en-US', { timeZone: profile.timezone,
      weekday: 'short' }).format(new Date(visit.booking.starts_at)));
    expect(day).toBeGreaterThanOrEqual(0);
    const updatedProfile = await manager.request.put(`/api/technicians/${profile.id}`, {
      headers: { 'X-CSRF-Token': csrf, 'If-Match': `"${profile.version}"` },
      data: { ...originalProfile, work_hours: { [String((day + 1) % 7)]: ['08:00', '17:00'] } },
    });
    expect(updatedProfile.ok(), await updatedProfile.text()).toBeTruthy();
    profileVersion = (await updatedProfile.json()).version;
    const staleProfile = await manager.request.put(`/api/technicians/${profile.id}`, {
      headers: { 'X-CSRF-Token': csrf, 'If-Match': `"${profile.version}"` }, data: originalProfile,
    });
    expect(staleProfile.status()).toBe(409);
    expect((await staleProfile.json()).detail.reason).toBe('STALE_VERSION');
    await manager.getByRole('button', { name: "Pencereyi kapat" }).click();
    await manager.getByRole('button', { name: "Yenile", exact: true }).click();
    await expect(row).toContainText('Servis veya yol süresi çalışma saatlerinin dışında.');
    const operationalBlock = tech.waitForResponse(r => r.url().endsWith(`/visits/${visit.id}/transition`));
    await tech.getByRole('button', { name: "Yola çık", exact: true }).click();
    const operational = await operationalBlock;
    expect(operational.status()).toBe(409);
    expect((await operational.json()).detail.reasons).toContain('OUTSIDE_WORKING_HOURS');
    await expect(tech.getByRole('alert')).toContainText('Servis veya yol süresi çalışma saatlerinin dışında.');
    const blockedVisit = await (await tech.request.get(`/api/visits/${visit.id}`)).json();
    expect(blockedVisit.status).toBe('SCHEDULED');
    expect(blockedVisit.version).toBe(current.version);
    expect(blockedVisit.booking).toEqual(current.booking);
  } finally {
    if (profileVersion !== undefined) {
      const restoredProfile = await manager.request.put(`/api/technicians/${profile.id}`, {
        headers: { 'X-CSRF-Token': csrf, 'If-Match': `"${profileVersion}"` }, data: originalProfile,
      });
      expect(restoredProfile.ok(), await restoredProfile.text()).toBeTruthy();
      expect((await restoredProfile.json()).work_hours).toEqual(originalProfile.work_hours);
    }
    const restored = await manager.request.put(`/api/technicians/${profile.id}/skills`, {
      headers: { 'X-CSRF-Token': csrf, 'If-Match': `"${changedVersion}"` },
      data: { skill_id: skill.skill_id, level: skill.level, verified: !!skill.verified_by,
        certification: skill.certification, valid_until: skill.valid_until },
    });
    expect(restored.ok(), await restored.text()).toBeTruthy();
    const restoredSkill = await restored.json();
    expect(!!restoredSkill.verified_by).toBe(!!skill.verified_by);
    expect(restoredSkill.level).toBe(skill.level);
    expect(restoredSkill.certification).toBe(skill.certification);
    expect(Date.parse(restoredSkill.valid_until)).toBe(Date.parse(skill.valid_until));
    const attention = await (await manager.request.get('/api/scheduling/qualification-attention')).json();
    expect(attention.some((row: any) => row.booking_id === visit.booking.id)).toBe(false);
    // Review and departure checks did not change the confirmed booking.
    const finalVisit = await (await tech.request.get(`/api/visits/${visit.id}`)).json();
    expect(finalVisit.status).toBe('SCHEDULED');
    expect(finalVisit.booking).toEqual(visit.booking);
    const dialog = manager.getByRole('dialog');
    if (await dialog.isVisible()) await dialog.getByRole('button', { name: "Pencereyi kapat" }).click();
    await manager.getByRole('button', { name: "Yenile", exact: true }).click();
    await expect(manager.getByRole('region', { name: "Yeterlilik incelemesi" }).getByRole('row')
      .filter({ hasText: visit.work_order.reference })).toHaveCount(0);
    await managerContext.close();
    await techContext.close();
  }
});
