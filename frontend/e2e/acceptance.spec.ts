import { test, expect, type Page } from "@playwright/test";

async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("Synthetic-Testing-2026!");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.locator("nav button[aria-current=page]")).toHaveCount(1);
}

async function nav(page: Page, name: string) {
  const toggle = page.getByRole("button", { name: "Toggle navigation" });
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
      /Loading live field service|Loading report access|Loading your authorized report history/,
    ),
  ).toHaveCount(0);
}

const operational = [
  "Overview",
  "Servis talepleri",
  "Machines",
  "Work orders",
  "Intelligent dispatch",
  "Booking results",
  "Scheduling exceptions",
  "Skills & certifications",
  "Availability",
  "Visit verification",
  "Technician analytics",
];
for (const [role, email, screens] of [
  [
    "administrator",
    "admin@workbalance.test",
    [...operational, "Administration", "Report access"],
  ],
  ["manager", "manager@workbalance.test", operational],
  [
    "customer",
    "customer@marmara.test",
    ["Overview", "Servis talepleri", "My machines", "Work orders"],
  ],
  [
    "technician",
    "technician@workbalance.test",
    ["My schedule", "My skills", "My availability", "My analytics"],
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
      if (["Skills & certifications", "My skills"].includes(screen))
        await expect(
          page.getByText(/^MX-500 CNC service competency/).first(),
        ).toBeVisible();
      if (["Availability", "My availability"].includes(screen))
        await expect(
          page.getByRole("heading", { name: /availability/i }).last(),
        ).toBeVisible();
      if (screen === "Report access")
        await expect(
          page.getByRole("heading", {
            name: "Explicit administrator subject grant",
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
        /analytics|dispatch|Administration|Report access/i,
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
        detail: "Acceptance probe: temporary service outage.",
      }),
    });
  });
  const toggle = page.getByRole("button", { name: "Toggle navigation" });
  if (await toggle.isVisible()) await toggle.click();
  await page
    .locator("nav")
    .getByRole("button", { name: "Visit verification", exact: true })
    .click();
  await expect(page.getByRole("status")).toContainText(
    "Loading live field service data",
  );
  release();
  await expect(page.getByRole("alert")).toHaveText(
    "Acceptance probe: temporary service outage.",
  );
  await page.unroute("**/api/visits");
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Refresh", exact: true }),
  ).toBeEnabled();
  await page.getByLabel("Search visits").fill("NO-SUCH-PHASE4-VISIT");
  await expect(
    page.getByRole("heading", { name: "No visits in this view" }),
  ).toBeVisible();
});
