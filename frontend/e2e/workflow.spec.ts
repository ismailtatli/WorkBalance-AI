import { test, expect, type Page } from "@playwright/test";
const password = "Synthetic-Testing-2026!";
async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: /overview/i })).toBeVisible();
}
async function navigate(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
test("customer submits a real machine-specific request; manager reviews and updates its order", async ({
  page,
}, testInfo) => {
  const summary = `Browser verified fault ${testInfo.project.name}`;
  await login(page, "customer@marmara.test");
  await expect(
    page.getByRole("button", { name: "SR-2026-0118", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("CNC-028", { exact: true })).toHaveCount(0);
  await page
    .getByRole("button", { name: "New service request", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Installed machine").selectOption({
    label: "CNC-014 · MX-500 CNC · TÜPRAŞ",
  });
  await dialog.getByLabel("Issue summary").fill(summary);
  await dialog
    .getByLabel("Description", { exact: true })
    .fill("Sentetik üretim kontrolünde iş mili titreşimi gözlendi.");
  await dialog.getByLabel("Customer urgency").selectOption("CRITICAL");
  await dialog.getByLabel("Fault code *", { exact: true }).fill("E204");
  await dialog.getByLabel("Machine is stopped *").selectOption("true");
  await dialog.getByRole("button", { name: "Submit service request" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(summary, { exact: true })).toBeVisible();
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await login(page, "manager@workbalance.test");
  const row = page.getByRole("row").filter({ hasText: summary });
  await row.getByRole("button", { name: /^Open SR-/ }).click();
  await dialog.getByLabel("Manager priority").selectOption("LOW");
  await dialog
    .getByLabel("Review reason")
    .fill("Reviewed fault evidence and operational impact.");
  await dialog.getByRole("button", { name: "Record review" }).click();
  await expect(
    dialog.getByText("Accepted", { exact: true }).first(),
  ).toBeVisible();
  await expect(dialog.getByText("Critical", { exact: true })).toBeVisible();
  await expect(dialog.getByText("Low", { exact: true })).toBeVisible();
  await dialog.getByLabel("New work order status").selectOption("ON_HOLD");
  await dialog
    .getByLabel("Status change reason")
    .fill("Awaiting internal machine access approval.");
  await dialog.getByRole("button", { name: "Update work order" }).click();
  await expect(
    dialog.getByText("On hold", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    dialog.getByText("Work order status changed", { exact: true }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  await navigate(page, "Work orders");
  await expect(page.getByText(summary, { exact: true })).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
test("administrator creates customer, facility, model, machine and publishes a template", async ({
  page,
}, testInfo) => {
  const suffix = testInfo.project.name;
  await login(page, "admin@workbalance.test");
  await navigate(page, "Administration");
  await page.getByRole("button", { name: "Add customer", exact: true }).click();
  let dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Name", { exact: true })
    .fill(`Browser Customer ${suffix}`);
  await dialog.getByRole("button", { name: "Save record" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Sites", exact: true }).click();
  await page.getByRole("button", { name: "Add site", exact: true }).click();
  await dialog
    .getByLabel("Name", { exact: true })
    .fill(`Browser Facility ${suffix}`);
  await dialog
    .getByLabel("Customer", { exact: true })
    .selectOption({ label: `Browser Customer ${suffix}` });
  await dialog
    .getByLabel("Address", { exact: true })
    .fill("Synthetic facility address");
  await dialog.getByRole("button", { name: "Save record" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Models", exact: true }).click();
  await page.getByRole("button", { name: "Add model", exact: true }).click();
  await dialog
    .getByLabel("Name", { exact: true })
    .fill(`Browser Model ${suffix}`);
  await dialog.getByLabel("Manufacturer").fill("Synthetic Machine Works");
  await dialog.getByRole("button", { name: "Save record" }).click();
  await expect(dialog).toHaveCount(0);
  await page
    .locator(".catalog-tabs")
    .getByRole("button", { name: "Machines", exact: true })
    .click();
  await page.getByRole("button", { name: "Add machine", exact: true }).click();
  await dialog
    .getByLabel("Customer", { exact: true })
    .selectOption({ label: `Browser Customer ${suffix}` });
  await dialog
    .getByLabel("Site", { exact: true })
    .selectOption({ label: `Browser Facility ${suffix}` });
  await dialog
    .getByLabel("Machine model")
    .selectOption({ label: `Browser Model ${suffix}` });
  await dialog.getByLabel("Asset tag").fill(`BROWSER-${suffix}`);
  await dialog.getByLabel("Serial number").fill(`SYN-BROWSER-${suffix}`);
  await dialog.getByRole("button", { name: "Save record" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Templates", exact: true }).click();
  await page
    .getByRole("button", { name: "Add template version", exact: true })
    .click();
  await dialog.getByLabel("Name", { exact: true }).fill(`Assessment ${suffix}`);
  await dialog
    .getByLabel("Machine model")
    .selectOption({ label: `Browser Model ${suffix}` });
  await dialog
    .getByRole("button", { name: "Publish template version" })
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("cell", { name: new RegExp(`Assessment ${suffix}`) }),
  ).toBeVisible();
});
