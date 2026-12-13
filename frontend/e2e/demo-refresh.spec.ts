import { test, expect, type Page } from "@playwright/test";
async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("Synthetic-Testing-2026!");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: /overview|My service schedule/,
    }),
  ).toBeVisible();
}
async function nav(page: Page, name: string | RegExp) {
  const toggle = page.getByRole("button", { name: "Toggle navigation" });
  if (await toggle.isVisible()) await toggle.click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
test("English interface presents Turkish synthetic accounts, people and frozen report evidence", async ({
  page,
}, info) => {
  await login(page, "manager@workbalance.test");
  await expect(
    page.getByText(
      "all facilities, addresses, people and service records are fictional.",
      { exact: false },
    ),
  ).toBeVisible();
  const customers = await (await page.request.get("/api/customers")).json();
  expect(customers.map((c: any) => c.name)).toEqual(
    expect.arrayContaining([
      "TÜPRAŞ",
      "Ford Otomotiv",
      "Star Rafineri",
      "Oyak-Renault",
      "Toyota Otomotiv",
      "Arçelik",
      "TUSAŞ",
      "TPAO",
      "ASELSAN",
      "Mercedes-Benz Türk",
    ]),
  );
  const technicians = await (await page.request.get("/api/technicians")).json();
  expect(technicians.map((t: any) => t.name)).toEqual(
    expect.arrayContaining([
      "Emre Yılmaz", "Büşra Kaya", "Mert Aydın", "Zeynep Şahin", "Can Özdemir",
      "Elif Demir", "Ahmet Çelik", "Ece Koç", "Burak Yıldız", "Selin Aksoy",
    ]),
  );
  // Added acceptance records need not leave this seed among the latest six.
  await nav(page, /^Servis talepleri(?: \d+)?$/);
  await expect(
    page.getByText("Montaj fikstüründe emniyet kilidi hatası", {
      exact: true,
    }),
  ).toBeVisible();
  await page.screenshot({
    path: info.outputPath("manager.png"),
    fullPage: false,
  });
  await nav(page, "Technician analytics");
  await page
    .getByLabel("Technician", { exact: true })
    .selectOption({ label: "Elif Demir" });
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await page
    .getByRole("button", { name: "Generate snapshot", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: /Supported resolution rate/ }),
  ).toContainText("66.67%");
  await page.getByRole("button", { name: /Supported resolution rate/ }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /Visit #/ })
    .first()
    .click();
  const evidence = page.getByRole("dialog", { name: /Frozen evidence/ });
  await expect(
    evidence.getByRole("heading", { name: "Verified service notes" }),
  ).toBeVisible();
  await expect(
    evidence.getByText(/İş mili hizalaması doğrulandı/),
  ).toBeVisible();
  expect(
    await evidence
      .getByRole("region")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await page.screenshot({
    path: info.outputPath("evidence.png"),
    fullPage: false,
  });
  await page.keyboard.press("Escape");
  await nav(page, "Intelligent dispatch");
  if (info.project.name === "desktop") {
    const schedule = page.getByRole("region", { name: "Work order schedule" });
    expect(
      await schedule.evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true);
  }
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});
