// Non-destructive smoke of the deployed Docker frontend/API after restart.
import { chromium, expect } from "@playwright/test";
import { writeFile } from "node:fs/promises";
const browser = await chromium.launch();
const base = "http://localhost:8080";
const results = [];
try {
  for (const [email, role] of [
    ["admin@workbalance.test", "ADMINISTRATOR"],
    ["manager@workbalance.test", "SERVICE_MANAGER"],
    ["customer@marmara.test", "CUSTOMER"],
    ["technician@workbalance.test", "TECHNICIAN"],
  ]) {
    const context = await browser.newContext({
      viewport:
        role === "TECHNICIAN"
          ? { width: 390, height: 844 }
          : { width: 1440, height: 900 },
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const response = await page.goto(base);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-security-policy"]).toContain(
      "frame-ancestors 'none'",
    );
    await page.getByLabel("Email address").fill(email);
    await page
      .getByLabel("Password", { exact: true })
      .fill(process.env.DEMO_PASSWORD || "Synthetic-Demo-2026!");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(
      page.getByRole("heading", {
        level: 1,
        name: /overview|My service schedule/,
      }),
    ).toBeVisible();
    await expect(
      page.getByText(/Loading live field service|Loading workspace/),
    ).toHaveCount(0);
    const me = await page.request.get(base + "/api/auth/me");
    expect(me.status()).toBe(200);
    expect((await me.json()).role).toBe(role);
    expect(me.headers()["cache-control"]).toBe("no-store");
    const health = await page.request.get(base + "/api/health");
    expect((await health.json()).status).toBe("ok");
    await expect(page.getByRole("alert")).toHaveCount(0);
    const cookies = await context.cookies();
    const session = cookies.find((c) => c.name === "wb_session");
    expect(session.httpOnly).toBe(true);
    expect(session.sameSite).toBe("Lax");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    const toggle = page.getByRole("button", { name: "Toggle navigation" });
    if (await toggle.isVisible()) await toggle.click();
    const menuCount = await page.locator("nav button").count();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(
      page.getByRole("heading", { name: "Welcome back" }),
    ).toBeVisible();
    expect((await page.request.get(base + "/api/auth/me")).status()).toBe(401);
    expect(errors).toEqual([]);
    results.push({
      role,
      viewport: page.viewportSize(),
      visible_menu_count: menuCount,
      login_logout_and_database_health: true,
      browser_errors: errors,
      http_only_session: session.httpOnly,
      same_site: session.sameSite,
      secure_cookie: session.secure,
    });
    await context.close();
  }
  await writeFile(
    "../docs/phase4/runtime-smoke.json",
    JSON.stringify(
      {
        captured_at_utc: new Date().toISOString(),
        base_url: base,
        environment: "Local Docker; HTTP intentional, not production-ready TLS",
        results,
      },
      null,
      2,
    ) + "\n",
  );
  console.log(
    JSON.stringify({ deployed_role_smokes: results.length, passed: true }),
  );
} finally {
  await browser.close();
}
