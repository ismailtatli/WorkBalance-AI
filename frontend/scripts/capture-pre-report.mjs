// Captures actual application screens; no standalone HTML or image composition.
import { chromium, expect } from "@playwright/test";
import { mkdir, writeFile, readFile } from "node:fs/promises";
import { resolve } from "node:path";
const base = process.env.EVIDENCE_BASE_URL || "http://localhost:8080";
const password = process.env.DEMO_PASSWORD || "Synthetic-Demo-2026!";
const output = resolve("../docs/pre-report/screenshots");
await mkdir(output, { recursive: true });
const browser = await chromium.launch();
const captures = [];
async function role(email, mobile = false) {
  const context = await browser.newContext({
    viewport: mobile
      ? { width: 390, height: 844 }
      : { width: 1440, height: 900 },
    reducedMotion: "reduce",
  });
  const page = await context.newPage();
  await page.goto(base);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: /overview|My service schedule/,
    }),
  ).toBeVisible();
  return page;
}
async function nav(page, name) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
async function shot(page, filename, caption, metadata = {}) {
  await page.evaluate(() => document.fonts.ready);
  await expect(page.locator(".error:visible")).toHaveCount(0);
  await page.mouse.move(0, 0);
  const dialog = page.getByRole("dialog");
  let layout = null;
  if (await dialog.count()) {
    layout = await dialog.evaluate((el) => {
      const area = el.querySelector(".modal-scroll"),
        r = area.getBoundingClientRect();
      return {
        horizontal_overflow: area.scrollWidth > area.clientWidth,
        scrollable: area.scrollHeight > area.clientHeight,
        header_outside_scroll: !area.contains(el.querySelector("header")),
        scroll_region_height: area.clientHeight,
      };
    });
    if (layout.horizontal_overflow || !layout.header_outside_scroll)
      throw new Error(`Invalid dialog layout in ${filename}`);
  }
  await page.screenshot({
    path: resolve(output, filename),
    fullPage: false,
    animations: "disabled",
  });
  captures.push({
    filename,
    caption,
    viewport: page.viewportSize(),
    captured_at_utc: new Date().toISOString(),
    layout,
    ...metadata,
  });
  await writeFile(
    resolve(output, "manifest.json"),
    JSON.stringify(
      { status: "IN_PROGRESS", base_url: base, captures },
      null,
      2,
    ) + "\n",
  );
}
async function get(page, path) {
  const result = await page.request.get(base + "/api" + path);
  if (!result.ok()) throw new Error(await result.text());
  return result.json();
}
function wallTime(value) {
  const p = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Istanbul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(value));
  const v = (k) => p.find((x) => x.type === k).value;
  return `${v("year")}-${v("month")}-${v("day")}T${v("hour")}:${v("minute")}`;
}
async function modalFocus(page, selector, offset = 12) {
  await page.locator(".modal-scroll").evaluate(
    (el, args) => {
      const target = el.querySelector(args.selector);
      if (target)
        el.scrollTop +=
          target.getBoundingClientRect().top -
          el.getBoundingClientRect().top -
          args.offset;
    },
    { selector, offset },
  );
}
try {
  let req, orderId, reference, visit, dialog;
  const resume = process.argv.includes("--resume");
  const manager = await role("manager@workbalance.test");
  if (resume) {
    const previous = JSON.parse(
      await readFile(resolve(output, "manifest.json"), "utf8"),
    );
    captures.push(...previous.captures);
    const requests = await get(manager, "/requests");
    req = requests.find(
      (r) =>
        r.summary === "Demo iş mili titreşimi incelemesi" &&
        r.work_order?.status === "AWAITING_REVIEW",
    );
    if (!req)
      throw new Error("No controlled submitted visit exists to resume.");
    orderId = req.work_order.id;
    reference = req.work_order.reference;
    visit = (await get(manager, "/visits")).find(
      (v) => v.work_order.id === orderId && v.status === "SUBMITTED",
    );
    if (!visit) throw new Error("The controlled visit is not awaiting review.");
  } else {
    await expect(manager.locator(".stats .stat strong").first()).not.toHaveText(
      "—",
    );
    await shot(
      manager,
      "01-manager-dashboard.png",
      "Figure 1. Service manager dashboard displaying live PostgreSQL request totals and operational review queues. Counts describe synthetic business records, not benchmark or software test results.",
    );
    const customer = await role("customer@marmara.test");
    await expect(
      customer.locator(".stats .stat strong").first(),
    ).not.toHaveText("—");
    await shot(
      customer,
      "11-customer-portal.png",
      "Figure 11. Customer portal for the synthetic TÜPRAŞ account. The English interface presents Turkish business data and only this customer’s equipment and service history. Sites and people are fictional.",
    );
    await customer
      .getByRole("button", { name: "New service request", exact: true })
      .click();
    dialog = customer.getByRole("dialog");
    await dialog.getByLabel("Installed machine").selectOption({
      label: "CNC-014 · MX-500 CNC · TÜPRAŞ",
    });
    await dialog
      .getByLabel("Issue summary")
      .fill("Demo iş mili titreşimi incelemesi");
    await dialog
      .getByLabel("Description", { exact: true })
      .fill(
        "Sentetik demo: CNC-014 iş mili titreşimi / E204; bakım incelemesi talep ediliyor.",
      );
    await dialog.getByLabel("Customer urgency").selectOption("HIGH");
    await dialog.getByLabel("Fault code *", { exact: true }).fill("E204");
    await dialog.getByLabel("Machine is stopped *").selectOption("true");
    await dialog.getByLabel("Operating hours").fill("3240");
    await shot(
      customer,
      "02-customer-machine-specific-request.png",
      "Figure 2. Authenticated customer creates a CNC-014 request using the current MX-500 model-specific template. Typed fault assessment and customer urgency are submitted to the real API.",
    );
    const created = customer.waitForResponse(
      (r) =>
        r.url().endsWith("/api/requests") && r.request().method() === "POST",
    );
    await dialog
      .getByRole("button", { name: "Submit service request" })
      .click();
    req = await (await created).json();
    await manager.reload();
    await expect(
      manager.getByRole("button", { name: req.reference, exact: true }),
    ).toBeVisible();
    await manager
      .getByRole("button", { name: req.reference, exact: true })
      .click();
    dialog = manager.getByRole("dialog");
    await dialog.getByLabel("Manager priority").selectOption("HIGH");
    await dialog
      .getByLabel("Review reason")
      .fill("Sentetik demo: ekipman bağlamı ve operasyonel öncelik incelendi.");
    const reviewed = manager.waitForResponse(
      (r) =>
        r.url().endsWith(`/api/requests/${req.id}/review`) &&
        r.request().method() === "POST",
    );
    await dialog.getByRole("button", { name: "Record review" }).click();
    const accepted = await (await reviewed).json();
    orderId = accepted.work_order.id;
    reference = accepted.work_order.reference;
    await expect(dialog.getByText(reference, { exact: true })).toBeVisible();
    await expect(
      dialog.getByText(
        "No confirmed appointment yet. Planning and eligibility must be validated first.",
      ),
    ).toBeVisible();
    await manager.locator(".modal-scroll").evaluate((el) => {
      el.scrollTop = 0;
    });
    await shot(
      manager,
      "03-work-order-review.png",
      "Figure 3. Manager acceptance creates one linked work order with a separate operational priority and an audited request history.",
      { request_id: req.id, work_order_id: orderId, reference },
    );
    await dialog.getByRole("button", { name: "Close dialog" }).click();
    await nav(manager, "Work orders");
    await expect(manager.getByText(reference, { exact: true })).toBeVisible();
    await shot(
      manager,
      "12-work-order-register.png",
      "Figure 12. Work order register with Turkish fault context, English lifecycle statuses and direct access to the original service request.",
    );
    await nav(manager, "Intelligent dispatch");
    await expect(
      manager.getByRole("row").filter({ hasText: reference }),
    ).toBeVisible();
    await shot(
      manager,
      "14-intelligent-dispatch-board.png",
      "Figure 14. Operational dispatch board showing genuine current appointment windows and reason-coded scheduling states. Booking remains subject to CP-SAT proposals and independent validation.",
    );
    const orders = await get(manager, "/scheduling/orders");
    const seed = orders.find((o) => o.reference === "WO-2026-0118");
    if (!seed?.appointment_start)
      throw new Error(
        "Run the additive Phase 3 seed before capturing evidence.",
      );
    const origin = Date.parse(seed.appointment_start);
    await manager
      .getByRole("row")
      .filter({ hasText: reference })
      .getByRole("button", { name: "Plan & auto-dispatch" })
      .click();
    dialog = manager.getByRole("dialog");
    await dialog
      .getByLabel("Appointment start")
      .fill(wallTime(origin + 2 * 3600000));
    await dialog
      .getByLabel("Appointment end")
      .fill(wallTime(origin + 7 * 3600000));
    await dialog.getByLabel("Service complexity context").selectOption("HIGH");
    await dialog
      .getByRole("button", { name: "Confirm & automatically dispatch" })
      .click();
    await expect(
      manager.getByRole("dialog", { name: /Dispatch run/ }),
    ).toBeVisible();
    dialog = manager.getByRole("dialog");
    await dialog.getByLabel("Candidate view").selectOption("SUMMARY");
    await modalFocus(manager, ".candidate-list");
    await expect(
      dialog.getByText("INSUFFICIENT_COMPETENCY", { exact: true }),
    ).toBeVisible();
    await expect(
      dialog.getByText("BOOKING_CONFLICT", { exact: true }),
    ).toBeVisible();
    await shot(
      manager,
      "04-intelligent-dispatch-reasons.png",
      "Figure 4. Real dispatch evidence shows the selected technician’s estimated travel and backend-generated competency/conflict exclusions. The matrix is explicitly synthetic; no real driving-time claim is made.",
      { work_order_id: orderId },
    );
    await dialog.getByRole("button", { name: "Close dialog" }).click();
    await nav(manager, "Booking results");
    await expect(
      manager.getByText(`${reference} · CNC-014`, { exact: true }),
    ).toBeVisible();
    const visits = await get(manager, "/visits");
    visit = visits.find(
      (v) => v.work_order.id === orderId && v.booking.status === "CONFIRMED",
    );
    if (!visit)
      throw new Error("Independent validator did not commit a booking.");
    await shot(
      manager,
      "05-confirmed-booking.png",
      "Figure 5. Automatic booking results display a committed appointment linked to its original work order and service visit. The optimizer proposal became a booking only after independent current-state validation.",
      {
        work_order_id: orderId,
        booking_id: visit.booking.id,
        visit_id: visit.id,
      },
    );
    const technician = await role("technician@workbalance.test", true);
    await expect(
      technician.getByRole("button", { name: "Refresh", exact: true }),
    ).toBeEnabled();
    await shot(
      technician,
      "13-technician-workspace.png",
      "Figure 13. Mobile technician workspace for the fictional Emre Yılmaz. Assignment cards keep appointment, facility, status and the visit action together; the real assigned visit is opened from this screen.",
    );
    await technician.getByLabel("Search visits").fill(reference);
    await technician
      .getByRole("row")
      .filter({ hasText: reference })
      .getByRole("button", { name: "Open visit", exact: true })
      .click();
    dialog = technician.getByRole("dialog");
    await dialog
      .getByRole("button", { name: "Start travel", exact: true })
      .click();
    await dialog
      .getByRole("button", { name: "Arrive on site", exact: true })
      .click();
    await dialog
      .getByLabel("Service notes")
      .fill(
        "Sentetik CNC-014 bakımı: iş mili kontrolleri tamamlandı, E204 sonuçları kaydedildi.",
      );
    await dialog
      .getByLabel("Safety isolation confirmed", { exact: true })
      .selectOption("true");
    await dialog
      .getByLabel("Service checks completed", { exact: true })
      .selectOption("true");
    await dialog
      .getByLabel("Diagnostic evidence (optional)")
      .fill(
        "Sentetik ölçümler ve emniyet kilidi kontrolleri çözümü doğruluyor.",
      );
    await modalFocus(technician, ".review-form", 0);
    await shot(
      technician,
      "06-technician-mobile-service-visit.png",
      "Figure 6. Assigned technician records service notes and required checklist results in the real mobile visit workflow (390×844). Technician ownership and state transitions are enforced by the backend.",
      { work_order_id: orderId, visit_id: visit.id },
    );
    await dialog
      .getByRole("button", { name: "Submit for manager verification" })
      .click();
    await expect(
      dialog.getByText("Submitted", { exact: true }).first(),
    ).toBeVisible();
  }
  await nav(manager, "Visit verification");
  await manager.getByLabel("Search visits").fill(reference);
  await manager
    .getByRole("row")
    .filter({ hasText: reference })
    .getByRole("button", { name: "Review visit", exact: true })
    .click();
  dialog = manager.getByRole("dialog");
  await dialog
    .getByLabel("Verification reason")
    .fill(
      "Sentetik demo: tanı bulguları ve kontrol sonuçları kapanış öncesinde incelendi.",
    );
  await modalFocus(manager, ".submitted-report", 12);
  await shot(
    manager,
    "07-manager-visit-verification.png",
    "Figure 7. A manager inspects the submitted report and required checklist before independent verification. Only manager-verified visits qualify for the private analytics evidence set.",
    { work_order_id: orderId, visit_id: visit.id },
  );
  await dialog.getByRole("button", { name: "Record verification" }).click();
  await expect(dialog.getByText("Closed", { exact: true })).toBeVisible();
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  await nav(manager, "Technician analytics");
  await manager
    .getByLabel("Technician", { exact: true })
    .selectOption({ label: "Elif Demir" });
  await manager.getByLabel("Period start (UTC)").fill("2026-10-01");
  await manager.getByLabel("Period end, exclusive (UTC)").fill("2026-11-01");
  await manager
    .getByRole("button", { name: "Generate snapshot", exact: true })
    .click();
  await expect(
    manager.getByRole("button", { name: /Supported resolution rate/ }),
  ).toContainText("66.67%");
  await expect(
    manager.getByRole("button", { name: "Export JSON", exact: true }),
  ).toBeEnabled();
  await manager.locator(".report-heading").scrollIntoViewIfNeeded();
  await manager.evaluate(() => {
    const el = document.querySelector(".report-heading");
    window.scrollBy(0, el.getBoundingClientRect().top - 25);
  });
  await shot(
    manager,
    "08-evidence-based-technician-analytics.png",
    "Figure 8. Technician indicators use manager-verified synthetic visits from October 2026. Visit counts, percentage evidence, and authenticated rating responses are labelled by metric type; backend formulas and snapshot values are unchanged.",
  );
  await manager
    .getByRole("button", { name: /Supported resolution rate/ })
    .click();
  dialog = manager.getByRole("dialog");
  await dialog
    .getByRole("button", { name: /Visit #/ })
    .first()
    .click();
  dialog = manager.getByRole("dialog", { name: /Frozen evidence/ });
  await shot(
    manager,
    "09-report-formula-and-evidence.png",
    "Figure 9. The frozen report evidence exposes the original work order, verification and submission event identifiers, verified notes, diagnostic context, checklist results, formula-version context, and immutable snapshot reference. Access is checked by the backend.",
  );
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  const administrator = await role("admin@workbalance.test");
  await nav(administrator, "Skills & certifications");
  await expect(
    administrator.getByRole("heading", {
      name: "Technician skills & certifications",
    }),
  ).toBeVisible();
  await shot(
    administrator,
    "10-administrator-skills-certifications.png",
    "Figure 10. Administrator qualifications view displays persisted model-specific competency levels, manager verification, and certificate validity. Operational administrator access does not implicitly grant access to private technician reports.",
  );
  captures.sort((a,b)=>a.filename.localeCompare(b.filename));
  const manifest = {
    status: "COMPLETE",
    source: "Actual running React frontend and FastAPI/PostgreSQL application",
    base_url: base,
    synthetic_business_data: true,
    not_software_test_results: true,
    controlled_walkthrough: {
      request_id: req.id,
      work_order_id: orderId,
      booking_id: visit.booking.id,
      visit_id: visit.id,
      final_work_order_state: "CLOSED",
    },
    captures,
  };
  await writeFile(
    resolve(output, "manifest.json"),
    JSON.stringify(manifest, null, 2) + "\n",
  );
  await writeFile(
    resolve("../docs/pre-report/figure-captions.md"),
    "# Pre-Report figures\n\nThese figures are screenshots of the running application with explicitly synthetic business data. They do not represent real service performance or benchmark/test results.\n\n" +
      captures
        .map(
          (item) =>
            `![${item.caption}](${`screenshots/${item.filename}`})\n\n${item.caption}\n`,
        )
        .join("\n"),
  );
  console.log(
    JSON.stringify({
      screenshots: captures.length,
      output,
      walkthrough: manifest.controlled_walkthrough,
    }),
  );
} finally {
  await browser.close();
}
