import { test, expect, type Page } from "@playwright/test";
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
async function signout(page: Page) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
}
async function nav(page: Page, name: string) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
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
async function service(
  page: Page,
  reference: string,
  outcome: "RESOLVED" | "UNRESOLVED",
) {
  const row = page
    .getByRole("row")
    .filter({ hasText: reference })
    .filter({ has: page.getByText("Scheduled", { exact: true }) })
    .first();
  await row.getByRole("button", { name: "Open visit", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByRole("button", { name: "Start travel", exact: true })
    .click();
  await dialog
    .getByRole("button", { name: "Arrive on site", exact: true })
    .click();
  await dialog
    .getByLabel("Service notes")
    .fill("Sentetik bakım incelemesi tamamlandı; tanısal ölçümler kaydedildi.");
  await dialog
    .getByLabel("Safety isolation confirmed", { exact: true })
    .selectOption("true");
  await dialog
    .getByLabel("Service checks completed", { exact: true })
    .selectOption("true");
  await dialog.getByLabel("Service outcome").selectOption(outcome);
  if (outcome === "UNRESOLVED") {
    await dialog
      .getByLabel("Unresolved reason", { exact: true })
      .selectOption("PARTS_REQUIRED");
    await dialog
      .getByLabel("Evidence (required for unresolved work)")
      .fill(
        "Sentetik tanı bulgusu: iş mili yatağının değiştirilmesi gerekiyor.",
      );
  }
  await dialog
    .getByRole("button", { name: "Submit for manager verification" })
    .click();
  await expect(
    dialog.getByText("Submitted", { exact: true }).first(),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Close dialog" }).click();
}
async function verify(page: Page, reference: string) {
  await nav(page, "Visit verification");
  const row = page
    .getByRole("row")
    .filter({ hasText: reference })
    .filter({ has: page.getByText("Submitted", { exact: true }) })
    .first();
  await row.getByRole("button", { name: "Review visit", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Verification reason")
    .fill(
      "Sentetik servis bulguları zorunlu kontrol listesine göre incelendi.",
    );
  await dialog.getByRole("button", { name: "Record verification" }).click();
  await expect(
    dialog.getByText("Verified", { exact: true }).first(),
  ).toBeVisible();
  return dialog;
}
test("CP-SAT automatically books, technician executes, manager verifies and preserves follow-up", async ({
  page,
}, info) => {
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
  await nav(page, "Skills & certifications");
  await expect(
    page.getByRole("heading", { name: "Technician skills & certifications" }),
  ).toBeVisible();
  await expect(page.getByText("Büşra Kaya", { exact: true })).toBeVisible();
  await nav(page, "Availability");
  await expect(
    page.getByRole("heading", {
      name: "Technician availability",
      exact: true,
      level: 1,
    }),
  ).toBeVisible();
  await expect(
    page.getByText("Bookable intervals", { exact: true }).first(),
  ).toBeVisible();
  const orders = await (
    await page.request.get("/api/scheduling/orders")
  ).json();
  const seeded = orders.find((o: any) => o.reference === "WO-2026-0118");
  const base = Date.parse(seeded.appointment_start);
  await nav(page, "Intelligent dispatch");
  const row = page.getByRole("row").filter({ hasText: reference });
  await row.getByRole("button", { name: "Plan & auto-dispatch" }).click();
  let dialog = page.getByRole("dialog");
  await dialog
    .getByLabel("Appointment start")
    .fill(wallTime(base + 2 * 3600000));
  await dialog.getByLabel("Appointment end").fill(wallTime(base + 7 * 3600000));
  await dialog
    .getByRole("button", { name: "Confirm & automatically dispatch" })
    .click();
  await expect(
    page.getByRole("dialog", { name: /Dispatch run/ }),
  ).toBeVisible();
  dialog = page.getByRole("dialog");
  await expect(
    dialog.getByRole("heading", { name: "Committed booking results" }),
  ).toBeVisible();
  await expect(dialog.getByText(/Booking #/).last()).toBeVisible();
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  await nav(page, "Booking results");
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
      dialog.getByText("Follow up required", { exact: true }),
    ).toBeVisible();
    await dialog
      .getByRole("button", { name: "Plan follow-up under this work order" })
      .click();
    dialog = page.getByRole("dialog");
    await dialog
      .getByRole("button", { name: "Confirm & automatically dispatch" })
      .click();
    await expect(
      page.getByRole("dialog", { name: /Dispatch run/ }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Close dialog" }).click();
    await signout(page);
    await login(page, "technician@workbalance.test");
    await service(page, reference, "RESOLVED");
    await signout(page);
    await login(page, "manager@workbalance.test");
    dialog = await verify(page, reference);
  }
  await expect(dialog.getByText("Closed", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
