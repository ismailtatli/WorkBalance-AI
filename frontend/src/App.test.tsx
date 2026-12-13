import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
it.each(['ADMINISTRATOR', 'SERVICE_MANAGER'])('limits user management navigation to administrators (%s)', async (role) => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => ({ ok: true, status: 200, json: async () =>
    url === '/api/auth/me' ? { id: 1, name: 'Yönetici', email: 'admin@example.test', role, customer_id: null }
      : url === '/api/dashboard' ? {} : url === '/api/admin/users' ? { users: [], customers: [], active_administrators: 1 } : [] })));
  render(<App />);
  await screen.findByRole('heading', { name: 'Operations overview' });
  const navigation = screen.queryByRole('button', { name: 'Kullanıcı yönetimi' });
  if (role === 'ADMINISTRATOR') {
    expect(navigation).toBeInTheDocument();
    await userEvent.click(navigation!);
    expect(await screen.findByRole('region', { name: 'Kullanıcı yönetimi' })).toBeVisible();
  } else expect(navigation).not.toBeInTheDocument();
});
it("shows the server sign-in failure without opening a workspace", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: async () => ({ detail: "Sign in to continue." }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: async () => ({ detail: "Email or password is incorrect." }),
      }),
  );
  render(<App />);
  const user = userEvent.setup();
  await user.type(
    await screen.findByLabelText("Email address"),
    "invalid@example.test",
  );
  await user.type(screen.getByLabelText("Password"), "incorrect");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Email or password is incorrect.",
  );
  expect(
    screen.queryByRole("heading", { name: "Operations overview" }),
  ).not.toBeInTheDocument();
});
it("renders API-derived totals and request rows for the customer", async () => {
  const responses: Record<string, unknown> = {
    "/api/auth/me": {
      id: 3,
      name: "Deniz Kaya",
      role: "CUSTOMER",
      email: "customer@marmara.test",
      customer_id: 1,
    },
    "/api/dashboard": {
      submitted: 7,
      open_work_orders: 3,
      accepted: 4,
      rejected: 2,
      machines: 9,
    },
    "/api/requests": [
      {
        id: 118,
        reference: "SR-API-0118",
        summary: "Spindle vibration / E204",
        customer: "Marmara",
        site: "Gebze",
        machine: "CNC-014",
        model: "MX-500",
        status: "SUBMITTED",
        customer_urgency: "HIGH",
        manager_priority: null,
      },
    ],
    "/api/machines": [],
    "/api/work-orders": [],
    "/api/customers": [{ id: 1, name: "Marmara" }],
    "/api/sites": [],
    "/api/models": [],
  };
  vi.stubGlobal(
    "fetch",
    vi.fn((url: string) =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: async () => responses[url],
      }),
    ),
  );
  render(<App />);
  expect(await screen.findByText("SR-API-0118")).toBeInTheDocument();
  expect(
    within(screen.getByText("Awaiting review").closest("section")!).getByText(
      "7",
    ),
  ).toBeInTheDocument();
  expect(screen.getByText("9")).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Administration" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Kullanıcı yönetimi" })).not.toBeInTheDocument();
  expect(screen.getByText("Öncelik belirlenmedi")).toBeInTheDocument();
});
