import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
const password = "Synthetic-Testing-2026!";
async function login(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: /overview|My service schedule/,
    }),
  ).toBeVisible();
}
async function nav(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
async function logout(page: Page) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
}
test("private verified analytics has reproducible snapshots, traceable evidence and scoped export", async ({
  page,
}, info) => {
  await login(page, "manager@workbalance.test");
  await nav(page, "Technician analytics");
  await page
    .getByLabel("Technician", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await page
    .getByRole("button", { name: "Generate snapshot", exact: true })
    .click();
  const resolution = page.getByRole("button", {
    name: /Supported resolution rate/,
  });
  await expect(resolution).toContainText("66.67%");
  await expect(
    page.getByText("Evidence & report history", { exact: true }),
  ).toBeVisible();
  await resolution.click();
  let dialog = page.getByRole("dialog", { name: "Supported resolution rate" });
  await expect(dialog.getByText("Denominator", { exact: true })).toBeVisible();
  await dialog
    .getByRole("button", { name: /Visit #/ })
    .first()
    .click();
  dialog = page.getByRole("dialog", { name: /Frozen evidence/ });
  await expect(
    dialog.getByText("Verification event", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByText("Verified service notes", { exact: true }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export JSON", exact: true }).click();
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
  await nav(page, "My analytics");
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await expect(page.getByLabel("Technician", { exact: true })).toBeDisabled();
  await expect(
    page.getByRole("button", { name: /Supported resolution rate/ }),
  ).toContainText("66.67%");
  await logout(page);
  await login(page, "coastal.technician@workbalance.test");
  expect(
    (await page.request.get(`/api/reports/snapshots/${report.id}`)).status(),
  ).toBe(404);
  await nav(page, "My analytics");
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await page
    .getByRole("button", { name: "Generate snapshot", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: /Supported resolution rate/ }),
  ).toContainText("N/A");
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
    page.locator("nav").getByRole("button", { name: "Technician analytics" }),
  ).toHaveCount(0);
});
test("administrator needs an explicit report grant and separate evidence/export permission", async ({
  page,
}) => {
  await login(page, "admin@workbalance.test");
  await nav(page, "Technician analytics");
  await expect(
    page.getByRole("heading", { name: "No reporting access assigned" }),
  ).toBeVisible();
  await nav(page, "Report access");
  const section = page
    .getByRole("heading", { name: "Explicit administrator subject grant" })
    .locator("..")
    .locator("..");
  await section
    .getByLabel("Report subject", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await section.getByLabel("Read private reports").selectOption("true");
  await section
    .getByLabel("Grant reason")
    .fill(
      "Explicit synthetic read-only reporting grant for browser verification.",
    );
  await section.getByRole("button", { name: "Record explicit grant" }).click();
  await expect(page.getByRole("status")).toContainText("saved and audited");
  await nav(page, "Technician analytics");
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await expect(
    page.getByRole("button", { name: /Supported resolution rate/ }),
  ).toContainText("66.67%");
  await expect(
    page.getByRole("button", { name: "Export JSON" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: /Supported resolution rate/ }).click();
  await expect(
    page
      .getByRole("dialog")
      .getByRole("button", { name: /Visit #/ })
      .first(),
  ).toBeDisabled();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close dialog" })
    .click();
  await nav(page, "Report access");
  const revoke = page
    .getByRole("heading", { name: "Explicit administrator subject grant" })
    .locator("..")
    .locator("..");
  await revoke
    .getByLabel("Report subject", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await revoke.getByLabel("Read private reports").selectOption("false");
  await revoke
    .getByLabel("Grant reason")
    .fill("Revoke the temporary synthetic browser verification grant.");
  await revoke.getByRole("button", { name: "Record explicit grant" }).click();
  await expect(page.getByRole("status")).toContainText("saved and audited");
});
