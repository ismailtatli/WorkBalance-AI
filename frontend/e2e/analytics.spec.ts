import { test, expect, type Page } from "@playwright/test";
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
async function nav(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Menüyü aç veya kapat" }).isVisible())
    await page.getByRole("button", { name: "Menüyü aç veya kapat" }).click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
async function logout(page: Page) {
  if (await page.getByRole("button", { name: "Menüyü aç veya kapat" }).isVisible())
    await page.getByRole("button", { name: "Menüyü aç veya kapat" }).click();
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await expect(
    page.getByRole("heading", { name: "Hoş geldiniz" }),
  ).toBeVisible();
}
test("private verified analytics has reproducible snapshots, traceable evidence and scoped export", async ({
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
  const resolution = page.getByRole("button", {
    name: /Kanıtla desteklenen çözüm oranı/,
  });
  await expect(resolution).toContainText("%66,67");
  await expect(
    page.getByText("Kanıt ve rapor geçmişi", { exact: true }),
  ).toBeVisible();
  await resolution.click();
  let dialog = page.getByRole("dialog", { name: "Kanıtla desteklenen çözüm oranı" });
  await expect(dialog.getByText("Payda", { exact: true })).toBeVisible();
  await dialog
    .getByRole("button", { name: /Ziyaret #/ })
    .first()
    .click();
  dialog = page.getByRole("dialog", { name: /Dondurulmuş kanıt/ });
  await expect(
    dialog.getByText("Doğrulama olayı", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByText("Doğrulanmış servis notları", { exact: true }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Pencereyi kapat" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "JSON dışa aktar", exact: true }).click();
  const file = await download;
  const output = info.outputPath("private-report.json");
  await file.saveAs(output);
  const report = JSON.parse(await readFile(output, "utf8"));
  expect(report.report.no_overall_performance_score).toBe(true);
  expect(
    report.report.metrics.find((m: any) => m.key === "resolution_rate")
      .denominator,
  ).toBe(6);
  expect(report.evidence).toBeUndefined();
  await logout(page);
  await login(page, "report.technician@workbalance.test");
  await nav(page, "Analizlerim");
  await page.getByLabel("Dönem başlangıcı (UTC)").fill("2026-10-01");
  await page.getByLabel("Dönem bitişi, dahil değil (UTC)").fill("2026-11-01");
  await expect(page.getByLabel("Teknisyen", { exact: true })).toBeDisabled();
  await expect(
    page.getByRole("button", { name: /Kanıtla desteklenen çözüm oranı/ }),
  ).toContainText("%66,67");
  await logout(page);
  await login(page, "coastal.technician@workbalance.test");
  expect(
    (await page.request.get(`/api/reports/snapshots/${report.id}`)).status(),
  ).toBe(404);
  await nav(page, "Analizlerim");
  await page.getByLabel("Dönem başlangıcı (UTC)").fill("2026-10-01");
  await page.getByLabel("Dönem bitişi, dahil değil (UTC)").fill("2026-11-01");
  await page
    .getByRole("button", { name: "Rapor anlık görüntüsü oluştur", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: /Kanıtla desteklenen çözüm oranı/ }),
  ).toContainText("Hesaplanamadı");
  await logout(page);
  await login(page, "customer@marmara.test");
  expect(
    (
      await page.request.get(
        `/api/reports/snapshots/${report.id}/export?format=json`,
      )
    ).status(),
  ).toBe(403);
  await expect(
    page.locator("nav").getByRole("button", { name: "Teknisyen analizi" }),
  ).toHaveCount(0);
});
test("administrator needs an explicit report grant and separate evidence/export permission", async ({
  page,
}) => {
  await login(page, "admin@workbalance.test");
  await nav(page, "Teknisyen analizi");
  await expect(
    page.getByRole("heading", { name: "Rapor erişimi tanımlanmamış" }),
  ).toBeVisible();
  await nav(page, "Rapor erişimi");
  const section = page
    .getByRole("heading", { name: "Sistem yöneticisine teknisyen bazlı açık izin" })
    .locator("..")
    .locator("..");
  await section
    .getByLabel("Raporlanan teknisyen", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await section.getByLabel("Özel raporları oku").selectOption("true");
  await section
    .getByLabel("İzin gerekçesi")
    .fill(
      "Explicit synthetic read-only reporting grant for browser verification.",
    );
  await section.getByRole("button", { name: "Açık izni kaydet" }).click();
  await expect(page.getByRole("status")).toContainText("kaydedildi ve denetim geçmişine işlendi");
  await nav(page, "Teknisyen analizi");
  await page.getByLabel("Dönem başlangıcı (UTC)").fill("2026-10-01");
  await page.getByLabel("Dönem bitişi, dahil değil (UTC)").fill("2026-11-01");
  await expect(
    page.getByRole("button", { name: /Kanıtla desteklenen çözüm oranı/ }),
  ).toContainText("%66,67");
  await expect(
    page.getByRole("button", { name: "JSON dışa aktar" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: /Kanıtla desteklenen çözüm oranı/ }).click();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: /Ziyaret #/ })
      .first(),
  ).toBeDisabled();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Pencereyi kapat" })
    .click();
  await nav(page, "Rapor erişimi");
  const revoke = page
    .getByRole("heading", { name: "Sistem yöneticisine teknisyen bazlı açık izin" })
    .locator("..")
    .locator("..");
  await revoke
    .getByLabel("Raporlanan teknisyen", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await revoke.getByLabel("Özel raporları oku").selectOption("false");
  await revoke
    .getByLabel("İzin gerekçesi")
    .fill("Revoke the temporary synthetic browser verification grant.");
  await revoke.getByRole("button", { name: "Açık izni kaydet" }).click();
  await expect(page.getByRole("status")).toContainText("kaydedildi ve denetim geçmişine işlendi");
});
