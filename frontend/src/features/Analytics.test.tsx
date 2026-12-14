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
  expect(displayMetric({ value: null, unit: "percent" })).toBe("Hesaplanamadı");
  expect(displayMetric({ value: 66.67, unit: "percent" })).toBe("%66,67");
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
    await screen.findByRole("button", { name: "CSV dışa aktar" }),
  ).toBeDisabled();
  const user = userEvent.setup();
  await user.click(
    screen.getByRole("button", { name: /Kanıtla desteklenen çözüm oranı/ }),
  );
  const dialog = await screen.findByRole("dialog", {
    name: "Kanıtla desteklenen çözüm oranı",
  });
  expect(within(dialog).getByText("Hesaplama formülü")).toBeInTheDocument();
  expect(
    within(dialog).getByRole("button", { name: "Ziyaret #1" }),
  ).toBeDisabled();
  expect(
    within(dialog).getByText(/Kanıtla desteklenmeyen puan kullanılmaz/),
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
        name: "Sistem yöneticisi",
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
    screen.getByRole("button", { name: "Rapor anlık görüntüsü oluştur" }),
  ).toBeDisabled();
  const { act } = await import("@testing-library/react");
  await act(async () => {
    finishHistory([]);
  });
  expect(
    await screen.findByRole("heading", { name: "Bu dönem için rapor anlık görüntüsü yok" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Rapor anlık görüntüsü oluştur" }),
  ).toBeEnabled();
});

it("describes counts, averages and percentage denominators without misleading raw ratios", async () => {
  const { metricBasis, metricSupport } = await import("./Analytics");
  expect(
    metricBasis({ key: "verified_visits", numerator: 6, denominator: 1 }),
  ).toBe("6 yönetici tarafından doğrulanmış ziyaret");
  expect(
    metricBasis({ key: "customer_feedback", numerator: 13, denominator: 3 }),
  ).toBe("3 kimliği doğrulanmış müşteri yanıtı · 13 toplam değerlendirme puanı");
  expect(
    metricSupport({
      key: "customer_feedback",
      supporting_visit_count: 3,
      minimum_evidence: 3,
    }),
  ).toBe("Kanıt: 3 yanıt · Asgari 3");
  expect(
    metricBasis({ key: "resolution_rate", numerator: 4, denominator: 6 }),
  ).toBe("6 belgelenmiş sonuçta 4 kanıtla desteklenen çözüm");
  expect(
    metricBasis({ key: "appointment_adherence", numerator: 4, denominator: 5 }),
  ).toBe("5 kanıtlı ziyarette 4 randevu aralığında varış");
  expect(
    metricBasis({ key: "documentation", numerator: 6, denominator: 6 }),
  ).toBe("6 doğrulanmış ziyarette 6 eksiksiz rapor");
  expect(
    metricBasis({
      key: "procedure_compliance",
      numerator: 10,
      denominator: 12,
    }),
  ).toBe("12 kayıtlı kontrol maddesinde 10 başarılı madde");
});
