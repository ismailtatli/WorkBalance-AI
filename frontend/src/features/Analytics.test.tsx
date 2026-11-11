import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Analytics, { displayMetric } from "./Analytics";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
it("renders N/A rather than inventing a score when evidence is insufficient", () => {
  expect(displayMetric({ value: null, unit: "percent" })).toBe("N/A");
  expect(displayMetric({ value: 66.67, unit: "percent" })).toBe("66.67%");
});
it("opens formula evidence and respects backend export/evidence permissions", async () => {
  const today = new Date(),
    start = new Date(
      Date.UTC(today.getUTCFullYear(), today.getUTCMonth() - 1, 1),
    ).toISOString(),
    end = new Date(
      Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), 1),
    ).toISOString();
  const report = {
    id: 1,
    technician_id: 4,
    period_start: start,
    period_end: end,
    formula_version: "service-evidence-v1",
    revision: 1,
    evidence_hash: "a".repeat(64),
    created_at: today.toISOString(),
    permissions: { read: true, evidence: false, export: false },
    report: {
      qualified_visit_ids: [1],
      excluded_records: [],
      context: {
        unresolved_reasons: { PARTS_REQUIRED: 1 },
        complexity: { HIGH: 1 },
      },
      metrics: [
        {
          key: "resolution_rate",
          title: "Supported resolution rate",
          value: null,
          status: "INSUFFICIENT_EVIDENCE",
          missing_data_status: "INSUFFICIENT_EVIDENCE",
          numerator: 0,
          denominator: 1,
          unit: "percent",
          minimum_evidence: 3,
          supporting_visit_count: 1,
          formula:
            "100 × supported resolved visits / documented verified outcomes",
          formula_version: "service-evidence-v1",
          source_visit_ids: [1],
          source_service_event_ids: [2, 3],
          source_feedback_ids: [],
          excluded_records: [],
          context: {
            interpretation:
              "Unresolved work is not automatically technician fault.",
          },
        },
      ],
    },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => ({
      ok: true,
      status: 200,
      json: async () =>
        url.endsWith("/subjects")
          ? [
              {
                id: 4,
                name: "Avery Stone",
                timezone: "Europe/Istanbul",
                permissions: { read: true, evidence: false, export: false },
              },
            ]
          : url.endsWith("/capabilities")
            ? { formula_versions: ["service-evidence-v1"] }
            : url.endsWith("/snapshots")
              ? [
                  {
                    id: 1,
                    period_start: start,
                    period_end: end,
                    formula_version: "service-evidence-v1",
                    revision: 1,
                  },
                ]
              : report,
    })),
  );
  render(
    <Analytics
      user={{
        id: 2,
        email: "manager@test.example",
        name: "Manager",
        role: "SERVICE_MANAGER",
        customer_id: null,
      }}
    />,
  );
  expect(
    await screen.findByRole("button", { name: "Export CSV" }),
  ).toBeDisabled();
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: /Supported resolution rate/ }),
  );
  const dialog = await screen.findByRole("dialog", {
    name: "Supported resolution rate",
  });
  expect(within(dialog).getByText("Calculation formula")).toBeInTheDocument();
  expect(
    within(dialog).getByRole("button", { name: "Visit #1" }),
  ).toBeDisabled();
  expect(
    within(dialog).getByText(/No unsupported score is substituted/),
  ).toBeInTheDocument();
});
it("shows a permission error without private report contents", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 403,
      json: async () => ({
        detail: "Explicit reporting permission is required.",
      }),
    })),
  );
  render(
    <Analytics
      user={{
        id: 1,
        email: "admin@test.example",
        name: "Administrator",
        role: "ADMINISTRATOR",
        customer_id: null,
      }}
    />,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Explicit reporting permission",
  );
  expect(screen.queryByText("Avery Stone")).not.toBeInTheDocument();
});

it("keeps generation disabled until the selected reporting scope is loaded", async () => {
  let finishHistory!: (value: unknown) => void;
  const history = new Promise((resolve) => {
    finishHistory = resolve;
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => ({
      ok: true,
      status: 200,
      json: async () =>
        url.endsWith("/subjects")
          ? [
              {
                id: 5,
                name: "Jordan Vale",
                timezone: "Europe/Istanbul",
                permissions: { read: true, evidence: true, export: true },
              },
            ]
          : url.endsWith("/capabilities")
            ? { formula_versions: ["service-evidence-v1"] }
            : history,
    })),
  );
  render(
    <Analytics
      user={{
        id: 8,
        email: "coastal@test.example",
        name: "Jordan Vale",
        role: "TECHNICIAN",
        customer_id: null,
      }}
    />,
  );
  await screen.findByRole("option", { name: "Jordan Vale" });
  expect(
    screen.getByRole("button", { name: "Generate snapshot" }),
  ).toBeDisabled();
  const { act } = await import("@testing-library/react");
  await act(async () => {
    finishHistory([]);
  });
  expect(
    await screen.findByRole("heading", { name: "No snapshot for this period" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Generate snapshot" }),
  ).toBeEnabled();
});

it("describes counts, averages and percentage denominators without misleading raw ratios", async () => {
  const { metricBasis, metricSupport } = await import("./Analytics");
  expect(
    metricBasis({ key: "verified_visits", numerator: 6, denominator: 1 }),
  ).toBe("6 manager-verified visits");
  expect(
    metricBasis({ key: "customer_feedback", numerator: 13, denominator: 3 }),
  ).toBe("3 authenticated customer responses · 13 total rating points");
  expect(
    metricSupport({
      key: "customer_feedback",
      supporting_visit_count: 3,
      minimum_evidence: 3,
    }),
  ).toBe("Evidence: 3 responses · Minimum 3");
  expect(
    metricBasis({ key: "resolution_rate", numerator: 4, denominator: 6 }),
  ).toBe("4 supported resolutions from 6 documented outcomes");
  expect(
    metricBasis({ key: "appointment_adherence", numerator: 4, denominator: 5 }),
  ).toBe("4 within-window arrivals from 5 evidenced visits");
  expect(
    metricBasis({ key: "documentation", numerator: 6, denominator: 6 }),
  ).toBe("6 complete reports from 6 verified visits");
  expect(
    metricBasis({
      key: "procedure_compliance",
      numerator: 10,
      denominator: 12,
    }),
  ).toBe("10 passed items from 12 recorded checklist items");
});
