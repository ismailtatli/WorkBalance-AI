import { test, expect, type Page, type Locator } from "@playwright/test";
import { readFile } from "node:fs/promises";
const password = "Synthetic-Testing-2026!";
async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("E-posta adresi").fill(email);
  await page.getByLabel("Parola", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Giriş yap", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: /özet|Servis takvimim/,
    }),
  ).toBeVisible();
}
async function signout(page: Page) {
  if (await page.getByRole("button", { name: "Menüyü aç veya kapat" }).isVisible())
    await page.getByRole("button", { name: "Menüyü aç veya kapat" }).click();
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await expect(
    page.getByRole("heading", { name: "Hoş geldiniz" }),
  ).toBeVisible();
}
async function nav(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Menüyü aç veya kapat" }).isVisible())
    await page.getByRole("button", { name: "Menüyü aç veya kapat" }).click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
async function post(page: Page, path: string, data: unknown) {
  const csrf = (await page.context().cookies()).find(
    (c) => c.name === "wb_csrf",
  )!.value;
  const headers: Record<string, string> = { "X-CSRF-Token": csrf };
  if (/^\/requests\/\d+\/review$/.test(path)) {
    const current = await (await page.request.get("/api" + path.replace(/\/review$/, ""))).json();
    headers["If-Match"] = `"${current.version}"`;
  }
  const response = await page.request.post("/api" + path, {
    data,
    headers,
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.json();
}
function wallTime(value: number) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Istanbul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(value));
  const v = (type: string) => parts.find((p) => p.type === type)!.value;
  return `${v("year")}-${v("month")}-${v("day")}T${v("hour")}:${v("minute")}`;
}

// Real UI evidence round-trip on the visit already produced by CP-SAT.
const photo = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAMAAAADCAIAAADZSiLoAAAAEklEQVR4nGNkaGCAACYojcwCAA54AIZp6Rr0AAAAAElFTkSuQmCC", "base64");
const pdfEvidence = Buffer.from("JVBERi0xLjMKJeLjz9MKMSAwIG9iago8PAovUHJvZHVjZXIgKHB5cGRmKQo+PgplbmRvYmoKMiAwIG9iago8PAovVHlwZSAvUGFnZXMKL0NvdW50IDEKL0tpZHMgWyA0IDAgUiBdCj4+CmVuZG9iagozIDAgb2JqCjw8Ci9UeXBlIC9DYXRhbG9nCi9QYWdlcyAyIDAgUgo+PgplbmRvYmoKNCAwIG9iago8PAovVHlwZSAvUGFnZQovUmVzb3VyY2VzIDw8Cj4+Ci9NZWRpYUJveCBbIDAuMCAwLjAgMTUwIDE1MCBdCi9QYXJlbnQgMiAwIFIKPj4KZW5kb2JqCnhyZWYKMCA1CjAwMDAwMDAwMDAgNjU1MzUgZiAKMDAwMDAwMDAxNSAwMDAwMCBuIAowMDAwMDAwMDU0IDAwMDAwIG4gCjAwMDAwMDAxMTMgMDAwMDAgbiAKMDAwMDAwMDE2MiAwMDAwMCBuIAp0cmFpbGVyCjw8Ci9TaXplIDUKL1Jvb3QgMyAwIFIKL0luZm8gMSAwIFIKPj4Kc3RhcnR4cmVmCjI1NgolJUVPRgo=", "base64");
async function attachEvidence(page: Page, dialog: Locator) {
  const title = await dialog.getByRole('heading', {name: /^Servis ziyareti #/}).innerText();
  const id = Number(title.match(/#(\d+)/)![1]);
  const path = `/api/visits/${id}`;
  const before = await (await page.request.get(path)).json();
  const section = dialog.getByRole('region', {name: 'Servis kanıt dosyaları'});
  const input = section.getByLabel('Fotoğraf veya PDF seçin');
  await input.setInputFiles({name: 'geçersiz.png', mimeType: 'image/png', buffer: Buffer.from('Sentetik geçersiz dosya')});
  let pending = page.waitForResponse(r => new URL(r.url()).pathname === path+'/attachments' && r.request().method() === 'POST');
  await section.getByRole('button', {name: 'Kanıt dosyasını yükle', exact: true}).click();
  expect((await pending).status()).toBe(415);
  await expect(section.getByRole('alert')).toContainText('Dosya içeriği geçersiz');
  const rejected = await (await page.request.get(path)).json();
  expect(rejected.version).toBe(before.version);
  expect(rejected.attachments).toEqual(before.attachments);
  for (const [name, mimeType, buffer] of [['ölçüm.png', 'image/png', photo], ['servis-raporu.pdf', 'application/pdf', pdfEvidence]] as const) {
    await input.setInputFiles({name, mimeType, buffer});
    pending = page.waitForResponse(r => new URL(r.url()).pathname === path+'/attachments' && r.request().method() === 'POST');
    await section.getByRole('button', {name: 'Kanıt dosyasını yükle', exact: true}).click();
    const result = await pending;
    expect(result.status(), await result.text()).toBe(201);
    const stored = await result.json();
    expect(JSON.stringify(stored)).not.toContain('storage_key');
    await expect(section.getByText(name, {exact: true})).toBeVisible();
    await expect(section.getByRole('button', {name: 'Kanıt dosyasını yükle', exact: true})).toBeEnabled();
  }
  await section.getByRole('button', {name: 'ölçüm.png önizle', exact: true}).click();
  await expect(section.getByRole('img', {name: 'ölçüm.png önizlemesi'})).toBeVisible();
  await expect.poll(() => section.getByRole('img').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(3);
  await section.getByRole('button', {name: 'Önizlemeyi kapat', exact: true}).click();
  return id;
}
async function reviewEvidence(page: Page, dialog: Locator) {
  const title = await dialog.getByRole('heading', {name: /^Servis ziyareti #/}).innerText();
  const id = Number(title.match(/#(\d+)/)![1]);
  const section = dialog.getByRole('region', {name: 'Servis kanıt dosyaları'});
  await expect(section.getByText('ölçüm.png', {exact: true})).toBeVisible();
  await expect(section.getByText('servis-raporu.pdf', {exact: true})).toBeVisible();
  const pending = page.waitForEvent('download');
  const response = page.waitForResponse(r => /\/attachments\/\d+\/download$/.test(new URL(r.url()).pathname));
  await section.getByRole('button', {name: 'servis-raporu.pdf indir', exact: true}).click();
  const result = await response;
  expect(result.status()).toBe(200);
  expect(result.headers()['cache-control']).toContain('no-store');
  expect(result.headers()['x-content-type-options']).toBe('nosniff');
  expect(result.headers()['content-disposition']).toContain('attachment');
  const download = await pending;
  expect(download.suggestedFilename()).toBe('servis-raporu.pdf');
  expect(await readFile((await download.path())!)).toEqual(pdfEvidence);
  return id;
}

async function service(
  page: Page,
  reference: string,
  outcome: "RESOLVED" | "UNRESOLVED",
) {
  const row = page
    .getByRole("row")
    .filter({ hasText: reference })
    .filter({ has: page.getByText("Planlandı", { exact: true }) })
    .first();
  await row.getByRole("button", { name: "Ziyareti aç", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("button", { name: "Yola çık", exact: true })
    .click();
  await dialog
    .getByRole("button", { name: "Tesise vardım", exact: true })
    .click();
  // Wait for the arrival transaction before capturing the evidence version.
  await expect(dialog.getByText("Tesiste", { exact: true }).first()).toBeVisible();
  await attachEvidence(page, dialog);
  await dialog
    .getByLabel("Servis notları")
    .fill("Sentetik bakım incelemesi tamamlandı; tanısal ölçümler kaydedildi.");
  await dialog
    .getByLabel("Güvenli izolasyon doğrulandı", { exact: true })
    .selectOption("true");
  await dialog
    .getByLabel("Servis kontrolleri tamamlandı", { exact: true })
    .selectOption("true");
  await dialog.getByLabel("Servis sonucu").selectOption(outcome);
  if (outcome === "UNRESOLVED") {
    await dialog
      .getByLabel("Çözülememe nedeni", { exact: true })
      .selectOption("PARTS_REQUIRED");
    await dialog
      .getByLabel("Kanıt (çözülemeyen işler için zorunlu)")
      .fill(
        "Sentetik tanı bulgusu: iş mili yatağının değiştirilmesi gerekiyor.",
      );
  }
  await dialog
    .getByRole("button", { name: "Yönetici doğrulamasına gönder" })
    .click();
  await expect(
    dialog.getByText("Gönderildi", { exact: true }).first(),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Pencereyi kapat" }).click();
}
async function verify(page: Page, reference: string) {
  await nav(page, "Ziyaret doğrulama");
  const row = page
    .getByRole("row")
    .filter({ hasText: reference })
    .filter({ has: page.getByText("Gönderildi", { exact: true }) })
    .first();
  await row.getByRole("button", { name: "Ziyareti incele", exact: true }).click();
  const dialog = page.getByRole("dialog");
  const visitId = await reviewEvidence(page, dialog);
  const submitted = await (await page.request.get(`/api/visits/${visitId}`)).json();
  await dialog
    .getByLabel("Doğrulama gerekçesi")
    .fill(
      "Sentetik servis bulguları zorunlu kontrol listesine göre incelendi.",
    );
  await dialog.getByRole("button", { name: "Doğrulamayı kaydet" }).click();
  await expect(
    dialog.getByText("Doğrulandı", { exact: true }).first(),
  ).toBeVisible();
  const verified = await (await page.request.get(`/api/visits/${visitId}`)).json();
  expect(verified.attachments).toEqual(submitted.attachments);
  expect(verified.events.find((event: any) => event.action === 'VISIT_SUBMITTED').details.attachments).toEqual(submitted.attachments);
  expect(verified.events.find((event: any) => event.action === 'VISIT_VERIFIED').details.verified_evidence.attachments).toEqual(submitted.attachments);
  expect(verified.events.filter((event: any) => event.action === 'EVIDENCE_ATTACHMENT_ADDED')).toHaveLength(2);
  return dialog;
}
test("CP-SAT automatically books, technician executes, manager verifies and preserves follow-up", async ({
  page,
}, info) => {
  test.setTimeout(120_000);
  await login(page, "customer@marmara.test");
  const machines = await (await page.request.get("/api/machines")).json();
  const machine = machines.find((m: any) => m.asset_tag === "CNC-014");
  const template = await (
    await page.request.get(`/api/machines/${machine.id}/template`)
  ).json();
  const request = await post(page, "/requests", {
    machine_id: machine.id,
    template_id: template.id,
    summary: `Phase 2 browser service ${info.project.name}`,
    description:
      "Sentetik sevk ve teknisyen servis süreci uçtan uca doğrulanıyor.",
    customer_urgency: "HIGH",
    service_type: "REPAIR",
    contact_name: "Sentetik İlgili",
    contact_email: "contact@example.test",
    answers: { fault_code: "E204", machine_stopped: true },
  });
  await signout(page);
  await login(page, "manager@workbalance.test");
  const reviewed = await post(page, `/requests/${request.id}/review`, {
    decision: "ACCEPT",
    manager_priority: "HIGH",
    note: "Confirmed machine requirements for browser dispatch verification.",
  });
  const reference = reviewed.work_order.reference;
  await nav(page, "Beceriler ve sertifikalar");
  await expect(
    page.getByRole("heading", { name: "Teknisyen becerileri ve sertifikaları" }),
  ).toBeVisible();
  await expect(page.getByText("Büşra Kaya", { exact: true })).toBeVisible();
  await nav(page, "Uygunluk");
  await expect(
    page.getByRole("heading", {
      name: "Teknisyen uygunluğu",
      exact: true,
      level: 1,
    }),
  ).toBeVisible();
  await expect(
    page.getByText("Rezervasyona uygun aralıklar", { exact: true }).first(),
  ).toBeVisible();
  const orders = await (
    await page.request.get("/api/scheduling/orders")
  ).json();
  const seeded = orders.find((o: any) => o.reference === "WO-2026-0118");
  const base = Date.parse(seeded.appointment_start);
  await nav(page, "Akıllı atama");
  const row = page.getByRole("row").filter({ hasText: reference });
  await row.getByRole("button", { name: "Planla ve otomatik ata" }).click();
  let dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Randevu başlangıcı")
    .fill(wallTime(base + 2 * 3600000));
  await dialog.getByLabel("Randevu bitişi").fill(wallTime(base + 7 * 3600000));
  await dialog
    .getByRole("button", { name: "Onayla ve otomatik ata" })
    .click();
  await expect(
    page.getByRole("dialog", { name: /Atama çalıştırması/ }),
  ).toBeVisible();
  dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("heading", { name: "Kaydedilen rezervasyon sonuçları" }),
  ).toBeVisible();
  await expect(dialog.getByText(/Rezervasyon #/).last()).toBeVisible();
  await dialog.getByRole("button", { name: "Pencereyi kapat" }).click();
  await nav(page, "Rezervasyon sonuçları");
  await expect(
    page.getByText(reference, { exact: false }).first(),
  ).toBeVisible();
  await signout(page);
  await login(page, "technician@workbalance.test");
  await service(
    page,
    reference,
    info.project.name === "desktop" ? "UNRESOLVED" : "RESOLVED",
  );
  await signout(page);
  await login(page, "manager@workbalance.test");
  dialog = await verify(page, reference);
  if (info.project.name === "desktop") {
    await expect(
      dialog.getByText("Takip gerekiyor", { exact: true }),
    ).toBeVisible();
    await dialog
      .getByRole("button", { name: "Bu iş emri altında takip planla" })
      .click();
    dialog = page.getByRole("dialog");
    await dialog
      .getByRole("button", { name: "Onayla ve otomatik ata" })
      .click();
    await expect(
      page.getByRole("dialog", { name: /Atama çalıştırması/ }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Pencereyi kapat" }).click();
    await signout(page);
    await login(page, "technician@workbalance.test");
    await service(page, reference, "RESOLVED");
    await signout(page);
    await login(page, "manager@workbalance.test");
    dialog = await verify(page, reference);
  }
  await expect(dialog.getByText("Kapandı", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Pencereyi kapat" }).click();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
