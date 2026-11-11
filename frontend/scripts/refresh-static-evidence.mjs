// Read existing records only; refresh the two figures affected by final visual QA.
import { chromium, expect } from "@playwright/test";
import { readFile, writeFile } from "node:fs/promises";
const root = "../docs/pre-report/screenshots/";
const manifest = JSON.parse(await readFile(root + "manifest.json", "utf8"));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    reducedMotion: "reduce",
  });
  await page.goto("http://localhost:8080");
  await page.getByLabel("Email address").fill("manager@workbalance.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.DEMO_PASSWORD || "Synthetic-Demo-2026!");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Operations overview", exact: true }),
  ).toBeVisible();
  await expect(page.locator('.stats .stat strong').first()).not.toHaveText('—');
  async function shot(filename) {
    await expect(page.getByRole("alert")).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    await page.mouse.move(0, 0);
    await page.screenshot({ path: root + filename, animations: "disabled" });
    const entry = manifest.captures.find((c) => c.filename === filename);
    entry.captured_at_utc = new Date().toISOString();
    entry.capture_context =
      "Current existing records after the completed synthetic walkthrough; final visual QA refresh.";
  }
  await page
    .locator("nav")
    .getByRole("button", { name: "Intelligent dispatch", exact: true })
    .click();
  const area = page.getByRole("region", { name: "Work order schedule" });
  await expect(page.locator(".dispatch-orders tbody tr").first()).toBeVisible();
  expect(await area.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await shot("14-intelligent-dispatch-board.png");
  await page
    .locator("nav")
    .getByRole("button", { name: "Technician analytics", exact: true })
    .click();
  await page
    .getByLabel("Technician", { exact: true })
    .selectOption({ label: "Elif Demir" });
  await page.getByLabel("Period start (UTC)").fill("2026-10-01");
  await page.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await expect(
    page.getByRole("button", { name: /Supported resolution rate/ }),
  ).toContainText("66.67%");
  await expect(
    page.getByRole("button", { name: "Export JSON", exact: true }),
  ).toBeEnabled();
  await page.locator(".report-heading").scrollIntoViewIfNeeded();
  await page.evaluate(() => {
    const el = document.querySelector(".report-heading");
    window.scrollBy(0, el.getBoundingClientRect().top - 25);
  });
  await shot("08-evidence-based-technician-analytics.png");
  manifest.captures.sort((a,b)=>a.filename.localeCompare(b.filename));
  await writeFile('../docs/pre-report/figure-captions.md', '# Pre-Report figures\n\nActual application captures with synthetic business data. Real company names are demo labels; facilities, addresses, people and service records are fictional.\n\n'+manifest.captures.map(c=>`![${c.caption}](screenshots/${c.filename})\n\n${c.caption}\n`).join('\n'));
  await writeFile(
    root + "manifest.json",
    JSON.stringify(manifest, null, 2) + "\n",
  );
  console.log(
    "Final static figures refreshed; dispatch actions fit and report exports are ready.",
  );
} finally {
  await browser.close();
}
