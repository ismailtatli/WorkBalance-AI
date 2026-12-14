import { test, expect, type Page, type Locator } from "@playwright/test";
async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("E-posta adresi").fill(email);
  await page
    .getByLabel("Parola", { exact: true })
    .fill("Synthetic-Testing-2026!");
  await page.getByRole("button", { name: "Giriş yap", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: /özet|Servis takvimim/,
    }),
  ).toBeVisible();
}
async function nav(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Menüyü aç veya kapat" }).isVisible())
    await page.getByRole("button", { name: "Menüyü aç veya kapat" }).click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
async function contained(locator: Locator) {
  expect(
    await locator.evaluate((el) => {
      const area = el.closest(".modal-scroll")!;
      const a = area.getBoundingClientRect(),
        b = el.getBoundingClientRect();
      return (
        b.top >= a.top - 1 &&
        b.bottom <= a.bottom + 1 &&
        b.left >= a.left - 1 &&
        b.right <= a.right + 1
      );
    }),
  ).toBe(true);
}
test("service request dialog preserves complete fields, keyboard scroll and focus", async ({
  page,
}, info) => {
  await login(page, "customer@marmara.test");
  const trigger = page.getByRole("button", {
    name: "Yeni servis talebi",
    exact: true,
  });
  await trigger.click();
  const dialog = page.getByRole("dialog");
  const region = dialog.getByRole("region", {
    name: "Yeni servis talebi içeriği",
  });
  await dialog.getByLabel("Makine", { exact: true }).selectOption({
    label: "CNC-014 · MX-500 CNC · TÜPRAŞ",
  });
  await dialog.getByLabel("Talep özeti").fill("Synthetic layout validation");
  await dialog
    .getByLabel("Açıklama", { exact: true })
    .fill("Machine-specific form layout validation with existing API data.");
  await dialog.getByLabel("Arıza kodu *", { exact: true }).fill("E204");
  await dialog.getByLabel("Makine durmuş durumda *").selectOption("true");
  await dialog.getByLabel("Çalışma saati").fill("3240");
  expect(await region.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  const submit = dialog.getByRole("button", { name: "Talebi gönder" });
  if (info.project.name === "desktop") {
    await dialog.getByLabel("Makine", { exact: true }).scrollIntoViewIfNeeded();
    await contained(dialog.getByLabel("Makine", { exact: true }));
    await submit.scrollIntoViewIfNeeded();
    await contained(submit);
  } else {
    await submit.scrollIntoViewIfNeeded();
    await contained(submit);
    await dialog.getByLabel("Makine", { exact: true }).scrollIntoViewIfNeeded();
    await contained(dialog.getByLabel("Makine", { exact: true }));
  }
  await dialog.getByRole("button", { name: "Pencereyi kapat" }).focus();
  await page.keyboard.press("Shift+Tab");
  await expect(submit).toBeFocused();
  await contained(submit);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
});
test("report metric and frozen evidence remain readable and scrollable", async ({
  page,
}, info) => {
  await login(page, "manager@workbalance.test");
  await nav(page, "Teknisyen analizi");
  await page
    .getByLabel("Teknisyen", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await page.getByLabel("Dönem başlangıcı (UTC)").fill("2026-10-01");
  await page.getByLabel("Dönem bitişi, dahil değil (UTC)").fill("2026-11-01");
  await page
    .getByRole("button", { name: "Rapor anlık görüntüsü oluştur", exact: true })
    .click();
  const visits = page.getByRole("button", { name: /Doğrulanmış servis ziyaretleri/ });
  await expect(visits).toContainText("6 yönetici tarafından doğrulanmış ziyaret");
  await expect(visits).not.toContainText("6 / 1");
  const feedback = page.getByRole("button", {
    name: /Kimliği doğrulanmış müşteri geri bildirimi/,
  });
  await expect(feedback).toContainText("3 kimliği doğrulanmış müşteri yanıtı");
  await expect(feedback).not.toContainText("13 / 3");
  await page.getByRole("button", { name: /Kanıtla desteklenen çözüm oranı/ }).click();
  let dialog = page.getByRole("dialog");
  let region = dialog.getByRole("region");
  expect(await region.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  if (info.project.name === "desktop") {
    await contained(dialog.getByText("Hesaplama formülü", { exact: true }));
    await contained(
      dialog.getByText("Kapsam dışı kayıtlar ve nedenleri", { exact: true }),
    );
  }
  await dialog
    .getByRole("button", { name: /Ziyaret #/ })
    .first()
    .click();
  dialog = page.getByRole("dialog", { name: /Dondurulmuş kanıt/ });
  region = dialog.getByRole("region");
  await expect(
    dialog.getByText("Doğrulama olayı", { exact: true }),
  ).toBeVisible();
  expect(await region.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  const proof = dialog.getByText(/Değiştirilemez rapor anlık görüntüsü #/);
  await proof.scrollIntoViewIfNeeded();
  await contained(proof);
  await expect(
    dialog.getByRole("button", { name: "Pencereyi kapat" }),
  ).toBeInViewport();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});
