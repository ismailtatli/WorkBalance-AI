import { test, expect, type Page } from "@playwright/test";

async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("E-posta adresi").fill(email);
  await page
    .getByLabel("Parola", { exact: true })
    .fill("Synthetic-Testing-2026!");
  await page.getByRole("button", { name: "Giriş yap", exact: true }).click();
  await expect(page.locator("nav button[aria-current=page]")).toHaveCount(1);
}

async function nav(page: Page, name: string) {
  const toggle = page.getByRole("button", { name: "Menüyü aç veya kapat" });
  if (await toggle.isVisible()) await toggle.click();
  await page
    .locator("nav")
    .getByRole("button", { name: new RegExp(`^${name}(?: \\d+)?$`) })
    .click();
  await expect(page.locator("nav button[aria-current=page]")).toContainText(
    name,
  );
  await expect(
    page.getByText(
      /Güncel saha servis|Rapor erişim ayarları|Yetkili olduğunuz rapor geçmişi/,
    ),
  ).toHaveCount(0);
}

const operational = [
  "Genel bakış",
  "Servis talepleri",
  "Makineler",
  "İş emirleri",
  "Akıllı atama",
  "Rezervasyon sonuçları",
  "Planlama istisnaları",
  "Beceriler ve sertifikalar",
  "Uygunluk",
  "Ziyaret doğrulama",
  "Teknisyen analizi",
];
for (const [role, email, screens] of [
  [
    "administrator",
    "admin@workbalance.test",
    [...operational, "Yönetim", "Rapor erişimi"],
  ],
  ["manager", "manager@workbalance.test", operational],
  [
    "customer",
    "customer@marmara.test",
    ["Genel bakış", "Servis talepleri", "Makinelerim", "İş emirleri"],
  ],
  [
    "technician",
    "technician@workbalance.test",
    ["Takvimim", "Becerilerim", "Uygunluğum", "Analizlerim"],
  ],
] as const) {
  test(`${role}: every authorized screen loads without API or browser errors`, async ({
    page,
  }) => {
    const failures: string[] = [];
    await login(page, email);
    page.on("pageerror", (error) => failures.push(error.message));
    page.on("response", (response) => {
      if (response.url().includes("/api/") && response.status() >= 400)
        failures.push(
          `${response.status()} ${new URL(response.url()).pathname}`,
        );
    });
    for (const screen of screens) {
      await nav(page, screen);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByRole("alert")).toHaveCount(0);
      if (["Beceriler ve sertifikalar", "Becerilerim"].includes(screen))
        await expect(
          page.getByText(/^MX-500 CNC servis yetkinliği/).first(),
        ).toBeVisible();
      if (["Uygunluk", "Uygunluğum"].includes(screen))
        await expect(
          page.getByRole("heading", { name: /uygunlu/i }).last(),
        ).toBeVisible();
      if (screen === "Rapor erişimi")
        await expect(
          page.getByRole("heading", {
            name: "Sistem yöneticisine teknisyen bazlı açık izin",
          }),
        ).toBeVisible();
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
    }
    expect(failures).toEqual([]);
    const navNames = await page.locator("nav button").allTextContents();
    if (role === "customer")
      expect(navNames.join(" ")).not.toMatch(
        /analytics|dispatch|Yönetim|Rapor erişimi/i,
      );
    if (role === "technician") expect(navNames).toHaveLength(4);
  });
}

test("field-service loading, API failure, retry and empty state remain usable", async ({
  page,
}) => {
  await login(page, "manager@workbalance.test");
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/visits", async (route) => {
    await gate;
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({
        detail: "Kabul denemesi: geçici servis kesintisi.",
      }),
    });
  });
  const toggle = page.getByRole("button", { name: "Menüyü aç veya kapat" });
  if (await toggle.isVisible()) await toggle.click();
  await page
    .locator("nav")
    .getByRole("button", { name: "Ziyaret doğrulama", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText(
    "Güncel saha servis verileri",
  );
  release();
  await expect(page.getByRole("alert")).toHaveText(
    "Kabul denemesi: geçici servis kesintisi.",
  );
  await page.unroute("**/api/visits");
  await page.getByRole("button", { name: "Yenile", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Yenile", exact: true }),
  ).toBeEnabled();
  await page.getByLabel("Ziyaret ara").fill("NO-SUCH-PHASE4-VISIT");
  await expect(
    page.getByRole("heading", { name: "Bu görünümde ziyaret yok" }),
  ).toBeVisible();
});
