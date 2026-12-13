import { test, expect, type Page, type Locator } from "@playwright/test";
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
async function nav(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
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
  await dialog.getByLabel("Makine").selectOption({
    label: "CNC-014 · MX-500 CNC · TÜPRAŞ",
  });
  await dialog.getByLabel("Talep özeti").fill("Synthetic layout validation");
  await dialog
    .getByLabel("Açıklama", { exact: true })
    .fill("Machine-specific form layout validation with existing API data.");
  await dialog.getByLabel("Fault code *", { exact: true }).fill("E204");
  await dialog.getByLabel("Machine is stopped *").selectOption("true");
  await dialog.getByLabel("Operating hours").fill("3240");
  expect(await region.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  const submit = dialog.getByRole("button", { name: "Talebi gönder" });
  if (info.project.name === "desktop") {
    await dialog.getByLabel("Makine").scrollIntoViewIfNeeded();
    await contained(dialog.getByLabel("Makine"));
    await submit.scrollIntoViewIfNeeded();
    await contained(submit);
  } else {
    await submit.scrollIntoViewIfNeeded();
    await contained(submit);
    await dialog.getByLabel("Makine").scrollIntoViewIfNeeded();
    await contained(dialog.getByLabel("Makine"));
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
  await nav(page, "Technician analytics");
  await page
    .getByLabel("Technician", { exact: true })
    .selectOption({ label: "Zeynep Şahin" });
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await page
    .getByRole("button", { name: "Generate snapshot", exact: true })
    .click();
  const visits = page.getByRole("button", { name: /Verified service visits/ });
  await expect(visits).toContainText("6 manager-verified visits");
  await expect(visits).not.toContainText("6 / 1");
  const feedback = page.getByRole("button", {
    name: /Authenticated customer feedback/,
  });
  await expect(feedback).toContainText("3 authenticated customer responses");
  await expect(feedback).not.toContainText("13 / 3");
  await page.getByRole("button", { name: /Supported resolution rate/ }).click();
  let dialog = page.getByRole("dialog");
  let region = dialog.getByRole("region");
  expect(await region.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  if (info.project.name === "desktop") {
    await contained(dialog.getByText("Calculation formula", { exact: true }));
    await contained(
      dialog.getByText("Excluded records & reasons", { exact: true }),
    );
  }
  await dialog
    .getByRole("button", { name: /Visit #/ })
    .first()
    .click();
  dialog = page.getByRole("dialog", { name: /Frozen evidence/ });
  region = dialog.getByRole("region");
  await expect(
    dialog.getByText("Verification event", { exact: true }),
  ).toBeVisible();
  expect(await region.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  const proof = dialog.getByText(/Immutable report snapshot #/);
  await proof.scrollIntoViewIfNeeded();
  await contained(proof);
  await expect(
    dialog.getByRole("button", { name: "Close dialog" }),
  ).toBeInViewport();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});
