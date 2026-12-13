import { test, expect, type Page } from '@playwright/test';

async function login(page: Page, email: string) {
  await page.goto('/');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill('Synthetic-Testing-2026!');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.locator('nav button[aria-current=page]')).toHaveCount(1);
}

async function nav(page: Page, name: string) {
  const toggle = page.getByRole('button', { name: 'Toggle navigation' });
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
    await nav(manager, 'Scheduling exceptions');
    const review = manager.getByRole('region', { name: 'Qualification review' });
    await expect(review).toBeVisible();
    const row = review.getByRole('row').filter({ hasText: visit.work_order.reference });
    await expect(row).toContainText('Unverified skill');
    await row.getByRole('button', { name: 'Review booking' }).click();
    await expect(manager.getByRole('dialog')).toContainText(visit.work_order.reference);
    await expect(manager.getByRole('button', { name: 'Cancel booking & require follow-up' })).toBeVisible();
    await nav(tech, 'My schedule');
    const assigned = tech.getByRole('row').filter({ hasText: visit.work_order.reference }).first();
    await assigned.getByRole('button', { name: 'Open visit', exact: true }).click();
    const blocked = tech.waitForResponse(r => r.url().endsWith(`/visits/${visit.id}/transition`));
    await tech.getByRole('button', { name: 'Start travel', exact: true }).click();
    const rejection = await blocked;
    expect(rejection.status()).toBe(409);
    expect((await rejection.json()).detail.reasons).toContain('UNVERIFIED_SKILL');
    await expect(tech.getByRole('alert')).toContainText('Zorunlu beceri doğrulanmamış.');
    const current = await (await tech.request.get(`/api/visits/${visit.id}`)).json();
    expect(current.status).toBe('SCHEDULED');
    expect(current.booking.status).toBe('CONFIRMED');
  } finally {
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
    await managerContext.close();
    await techContext.close();
  }
});
