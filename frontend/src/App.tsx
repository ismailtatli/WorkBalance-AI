import {
  useEffect,
  useState,
  useRef,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  Activity,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Building2,
  Check,
  ChevronRight,
  ClipboardList,
  Clock3,
  Command,
  Factory,
  Layers3,
  LayoutDashboard,
  LogOut,
  Menu,
  Plus,
  Search,
  Settings2,
  ShieldCheck,
  Wrench,
  X,
} from "lucide-react";
import {
  api,
  send,
  label,
  type Row,
  type User,
  type TemplateField,
} from "./api";

import { Badge, ErrorMessage, Field } from "./components";
import { Modal } from "./components";
import RequestForm from "./features/RequestForm";
import RequestDetail from "./features/RequestDetail";
import { requestLabel } from './features/requestText';
import Catalog from "./features/Catalog";
import UserManagement from "./features/UserManagement";
import Scheduling from "./features/Scheduling";
import Analytics from "./features/Analytics";
import ReportAccess from "./features/ReportAccess";
import CustomerFeedback from "./features/CustomerFeedback";

function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      onLogin(
        await api<User>("/auth/login", send("POST", Object.fromEntries(form))),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <div className="login-story">
        <div className="brand">
          <span className="brand-mark">
            <Activity />
          </span>
          <span>
            WorkBalance<span className="brand-ai">AI</span>
          </span>
        </div>
        <span className="eyebrow">FIELD SERVICE, CONNECTED.</span>
        <h1>
          Clarity for every
          <br />
          service decision.
        </h1>
        <p>
          From the first fault report to a reviewed work order. One shared view
          of your machines, customers, and service operations.
        </p>
        <div className="login-flow">
          <span>
            <Factory />
            Machine
          </span>
          <ChevronRight />
          <span>
            <ClipboardList />
            Request
          </span>
          <ChevronRight />
          <span>
            <Wrench />
            Work order
          </span>
        </div>
        <div className="login-footer">
          <ShieldCheck size={18} /> Role-based access · Customer isolation ·
          Auditable decisions
        </div>
      </div>
      <div className="login-form">
        <div className="login-box">
          <span className="eyebrow">YOUR OPERATIONS WORKSPACE</span>
          <h2>Welcome back</h2>
          <p>Sign in to continue to WorkBalance AI.</p>
          <form onSubmit={submit}>
            <Field name="Email address">
              <input
                autoFocus
                required
                type="email"
                name="email"
                autoComplete="username"
                placeholder="you@company.com"
              />
            </Field>
            <Field name="Password">
              <input
                required
                type="password"
                name="password"
                autoComplete="current-password"
              />
            </Field>
            <ErrorMessage message={error} />
            <button className="primary full" disabled={busy}>
              {busy ? "Signing in…" : "Sign in"}
              <ArrowRight size={17} />
            </button>
          </form>
          <div className="demo-note">
            <span className="tiny-dot" />
            Development environment
            <p>
              Demo accounts contain explicitly synthetic data. Credentials are
              documented in the project README.
            </p>
          </div>
        </div>
        <small>WorkBalance AI · Phase 3 field service</small>
      </div>
    </main>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null),
    [initializing, setInitializing] = useState(true);
  const [focusOrder, setFocusOrder] = useState<number | null>(null);
  const [page, setPage] = useState("overview"),
    [mobile, setMobile] = useState(false);
  const [data, setData] = useState<Row>({}),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(false);
  const [revision, setRevision] = useState(0),
    [query, setQuery] = useState(""),
    [filter, setFilter] = useState("ALL");
  const [requestMachineId, setRequestMachineId] = useState<number | null>(null);
  const [create, setCreate] = useState(false),
    [selected, setSelected] = useState<number | null>(null),
    [notice, setNotice] = useState("");
  const customer = user?.role === "CUSTOMER",
    administrator = user?.role === "ADMINISTRATOR",
    technician = user?.role === "TECHNICIAN";
  useEffect(() => {
    api<User>("/auth/me")
      .then((u) => {
        setUser(u);
        if (u.role === "TECHNICIAN") setPage("schedule");
      })
      .catch(() => {})
      .finally(() => setInitializing(false));
  }, []);
  useEffect(() => {
    if (!user || technician) return;
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      api("/dashboard"),
      api<Row[]>("/requests"),
      api<Row[]>("/machines"),
      api<Row[]>("/work-orders"),
      api<Row[]>("/customers"),
      api<Row[]>("/sites"),
      api<Row[]>("/models"),
      administrator ? api<Row[]>("/admin/templates") : Promise.resolve([]),
    ])
      .then(
        ([
          stats,
          requests,
          machines,
          orders,
          customers,
          sites,
          models,
          templates,
        ]) => {
          if (active)
            setData({
              stats,
              requests,
              machines,
              orders,
              customers,
              sites,
              models,
              templates,
            });
        },
      )
      .catch((e) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user, revision, administrator, technician, page]);
  const refresh = (message: string) => {
    setRevision((x) => x + 1);
    setNotice(message);
  };
  const navigate = (next: string) => {
    setPage(next);
    setQuery("");
    setFilter("ALL");
    setMobile(false);
    setNotice("");
  };
  if (initializing)
    return <div className="loading-screen">Connecting to your workspace…</div>;
  if (!user)
    return (
      <Login
        onLogin={(u) => {
          setUser(u);
          if (u.role === "TECHNICIAN") setPage("schedule");
        }}
      />
    );
  const requests: Row[] = (data.requests || []).filter(
    (r: Row) =>
      `${r.reference} ${r.summary} ${r.customer} ${r.machine}`
        .toLowerCase()
        .includes(query.toLowerCase()) &&
      (filter === "ALL" || r.status === filter),
  );
  const titles: Record<string, string> = {
    overview: customer ? "Service overview" : "Operations overview",
    requests: "Servis talepleri",
    machines: "Machine registry",
    orders: "Work orders",
    catalog: "Administration",
    users: "Kullanıcı yönetimi",
    dispatch: "Intelligent dispatch",
    results: "Automatic booking results",
    exceptions: "Scheduling exceptions",
    technicians: "Skills & certifications",
    availability: "Technician availability",
    visits: "Visit verification & follow-up",
    schedule: "My service schedule",
    analytics: "Technician analytics",
    "report-access": "Report access management",
  };
  const descriptions: Record<string, string> = {
    overview: customer
      ? "Track equipment, request service and follow your team's progress."
      : "Prioritize incoming work and keep service delivery moving.",
    requests:
      "Makineye özel servis taleplerini, ek bilgi yanıtlarını ve inceleme durumunu izleyin.",
    machines:
      "Installed equipment, facility context and machine-specific service forms.",
    orders: "One traceable record from acceptance to verified resolution.",
    dispatch:
      "Match verified capability, availability and estimated travel before booking.",
    results:
      "Confirmed appointments committed through the independent booking validator.",
    exceptions:
      "Review the work that needs planning input or an eligible resource.",
    technicians:
      "Verified capabilities, certificates and the people behind each assignment.",
    availability: "Working calendars, bookable intervals and approved leave.",
    visits:
      "Review service evidence, return corrections and confirm the next step.",
    schedule:
      "Your assignments, site context and service reporting in one workspace.",
    analytics:
      "Descriptive indicators with published formulas and traceable source evidence.",
    catalog:
      "Manage customer accounts, facilities, equipment and service templates.",
    users: "Kullanıcı hesaplarını, rolleri ve erişim durumunu yönetin.",
    "report-access":
      "Assign explicit reporting permissions and maintain subject privacy.",
  };
  const visibleOrders = (data.orders || []).filter(
    (o: Row) =>
      (filter === "ALL" || o.status === filter) &&
      `${o.reference} ${o.request.reference} ${o.request.machine} ${o.request.summary}`
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  const stats = data.stats;
  return (
    <div className="shell">
      <aside className={mobile ? "sidebar open" : "sidebar"}>
        <div className="brand">
          <span className="brand-mark">
            <Activity size={22} />
          </span>
          <span>
            WorkBalance<span className="brand-ai">AI</span>
          </span>
        </div>
        <div className="workspace">
          <span className="workspace-icon">
            {customer
              ? (data.customers?.[0]?.name || "Customer")
                  .slice(0, 2)
                  .toLocaleUpperCase("tr-TR")
              : "WB"}
          </span>
          <div>
            <strong>
              {customer
                ? data.customers?.[0]?.name || "Customer workspace"
                : "Service operations"}
            </strong>
            <small>{label(user.role)} workspace</small>
          </div>
        </div>
        <span className="nav-label">WORKSPACE</span>
        <nav id="workspace-navigation" aria-label="Workspace navigation">
          {(technician
            ? [
                ["schedule", Clock3, "My schedule"],
                ["technicians", ShieldCheck, "My skills"],
                ["availability", Clock3, "My availability"],
                ["analytics", Activity, "My analytics"],
              ]
            : [
                ["overview", LayoutDashboard, "Overview"],
                ["requests", ClipboardList, "Servis talepleri"],
                ["machines", Factory, customer ? "My machines" : "Machines"],
                ["orders", Wrench, "Work orders"],
                ...(!customer
                  ? [
                      ["dispatch", Command, "Intelligent dispatch"],
                      ["results", Check, "Booking results"],
                      ["exceptions", ClipboardList, "Scheduling exceptions"],
                      ["technicians", ShieldCheck, "Skills & certifications"],
                      ["availability", Clock3, "Availability"],
                      ["visits", Wrench, "Visit verification"],
                      ["analytics", Activity, "Technician analytics"],
                    ]
                  : []),
                ...(administrator
                  ? [
                      ["catalog", Settings2, "Administration"],
                      ["users", ShieldCheck, "Kullanıcı yönetimi"],
                      ["report-access", ShieldCheck, "Report access"],
                    ]
                  : []),
              ]
          ).map(([key, Icon, title]) => {
            const NavIcon = Icon as typeof Activity;
            return (
              <button
                key={key as string}
                className={page === key ? "nav-link active" : "nav-link"}
                aria-current={page === key ? "page" : undefined}
                onClick={() => navigate(key as string)}
              >
                <NavIcon size={18} />
                {title as string}
                {key === "requests" && stats?.submitted > 0 && (
                  <span className="nav-count">{stats.submitted}</span>
                )}
              </button>
            );
          })}
        </nav>
        <div className="profile">
          <span className="avatar">
            {user.name
              .split(" ")
              .map((n) => n[0])
              .join("")}
          </span>
          <div>
            <strong>{user.name}</strong>
            <small>{label(user.role)}</small>
          </div>
          <button
            className="icon-button"
            aria-label="Sign out"
            onClick={async () => {
              try {
                await api("/auth/logout", { method: "POST" });
                setUser(null);
                setData({});
                setPage("overview");
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      {mobile && (
        <div className="sidebar-scrim" onClick={() => setMobile(false)} />
      )}
      <main className="main">
        <header className="topbar">
          <button
            className="icon-button mobile-toggle"
            aria-label="Toggle navigation"
            aria-expanded={mobile}
            aria-controls="workspace-navigation"
            onClick={() => setMobile(!mobile)}
          >
            <Menu />
          </button>
          <div className="breadcrumb">
            Workspace
            <ChevronRight size={14} />
            <strong>{titles[page]}</strong>
          </div>
          <div className="environment">
            <span className="tiny-dot" />
            Demo environment <span className="separator">/</span>{" "}
            <span>Synthetic business data</span>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <span className="eyebrow">
                {customer
                  ? "CUSTOMER PORTAL"
                  : technician
                    ? "TECHNICIAN WORKSPACE"
                    : "SERVICE OPERATIONS"}
              </span>
              <h1>{titles[page]}</h1>
              <p>{descriptions[page]}</p>
            </div>
            {!technician &&
              ["overview", "requests", "machines", "orders"].includes(page) && (
                <button
                  className="primary"
                  onClick={() => {
                    setRequestMachineId(null);
                    setCreate(true);
                  }}
                >
                  <Plus size={17} />
                  Yeni servis talebi
                </button>
              )}
          </div>
          <p className="demo-disclosure">
            <ShieldCheck size={14} /> Synthetic demonstration. Company names are
            used for context; all facilities, addresses, people and service
            records are fictional.
          </p>
          <ErrorMessage message={error} />
          {notice && (
            <div className="notice" role="status">
              <Check size={16} />
              {notice}
              <button
                aria-label="Dismiss notification"
                className="icon-button"
                onClick={() => setNotice("")}
              >
                <X size={15} />
              </button>
            </div>
          )}
          {!customer && page === "analytics" ? (
            <Analytics user={user} />
          ) : administrator && page === "report-access" ? (
            <ReportAccess />
          ) : !customer &&
            (technician ||
              [
                "dispatch",
                "results",
                "exceptions",
                "technicians",
                "availability",
                "visits",
                "schedule",
              ].includes(page)) ? (
            <Scheduling
              page={technician && page === "overview" ? "schedule" : page}
              user={user}
              revision={revision}
              onNotice={(message) => setNotice(message)}
              onNavigate={navigate}
              focusOrder={focusOrder}
              onClearFocus={() => setFocusOrder(null)}
            />
          ) : loading && !stats ? (
            <div className="panel empty" role="status">
              Loading live workspace data…
            </div>
          ) : (
            <>
              {page === "overview" && (
                <>
                  <div className="stats">
                    <Stat
                      title="Awaiting review"
                      value={stats?.submitted}
                      icon={<ClipboardList size={20} />}
                      description="Submitted service requests"
                      accent
                    />
                    <Stat
                      title="Active work orders"
                      value={stats?.open_work_orders}
                      icon={<Wrench size={20} />}
                      description="Orders awaiting service or verification"
                    />
                    <Stat
                      title="Registered machines"
                      value={stats?.machines}
                      icon={<Factory size={20} />}
                      description={
                        customer
                          ? "Equipment in your account"
                          : "Across customer facilities"
                      }
                    />
                  </div>
                  {!customer && stats?.work_order_status_counts && (
                    <div className="operations-strip">
                      <button onClick={() => navigate("visits")}>
                        <ShieldCheck size={18} />
                        <span>
                          <strong>
                            {stats.visit_status_counts?.SUBMITTED || 0} visits
                          </strong>
                          <small>Awaiting verification</small>
                        </span>
                        <ChevronRight size={15} />
                      </button>
                      <button onClick={() => navigate("exceptions")}>
                        <Clock3 size={18} />
                        <span>
                          <strong>{stats.scheduling_exceptions} orders</strong>
                          <small>Scheduling exceptions</small>
                        </span>
                        <ChevronRight size={15} />
                      </button>
                    </div>
                  )}
                </>
              )}
              {(page === "overview" || page === "requests") && (
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h2>
                        {page === "overview"
                          ? "Son servis talepleri"
                          : "Talep listesi"}{" "}
                        <span className="count">
                          {data.requests?.length || 0}
                        </span>
                      </h2>
                      <p>
                        {customer
                          ? "Taslaklarınızı düzenleyin ve taleplerinizin durumunu izleyin."
                          : "Gönderilmiş talepleri inceleyin ve sonraki adımı belirleyin."}
                      </p>
                    </div>
                    {page === "overview" && (
                      <button
                        className="text-button"
                        onClick={() => navigate("requests")}
                      >
                        Tümünü gör
                        <ArrowUpRight size={16} />
                      </button>
                    )}
                  </div>
                  <div className="table-toolbar">
                    <div className="tabs">
                      {["ALL", ...(customer ? ['DRAFT'] : []), "SUBMITTED", 'NEEDS_INFORMATION', "ACCEPTED", "REJECTED"].map((s) => (
                        <button
                          key={s}
                          className={filter === s ? "selected" : ""}
                          aria-pressed={filter === s}
                          onClick={() => setFilter(s)}
                        >
                          {s === "ALL" ? "Tüm talepler" : requestLabel(s)}
                        </button>
                      ))}
                    </div>
                    <label className="search">
                      <Search size={16} />
                      <input
                        aria-label="Talep ara"
                        placeholder="Talep ara…"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>TALEP / KONU</th>
                          <th>{customer ? "TESİS" : "MÜŞTERİ"}</th>
                          <th>MAKİNE</th>
                          <th>ACİLİYET / ÖNCELİK</th>
                          <th>DURUM</th>
                          <th aria-label="İşlemler" />
                        </tr>
                      </thead>
                      <tbody>
                        {(page === "overview"
                          ? requests.slice(0, 6)
                          : requests
                        ).map((r) => (
                          <tr key={r.id}>
                            <td>
                              <button
                                className="record-link"
                                onClick={() => setSelected(r.id)}
                              >
                                {r.reference}
                              </button>
                              <span className="cell-secondary summary">
                                {r.summary || 'Başlıksız taslak'}
                              </span>
                            </td>
                            <td>
                              {customer ? r.site : r.customer}
                              <span className="cell-secondary">
                                {customer ? "Müşteri tesisi" : r.site}
                              </span>
                            </td>
                            <td>
                              <span className="asset-tag">{r.machine}</span>
                              <span className="cell-secondary">{r.model}</span>
                            </td>
                            <td>
                              <span
                                className={`priority ${r.manager_priority?.toLowerCase() || ""}`}
                              >
                                <i />
                                {r.manager_priority
                                  ? requestLabel(r.manager_priority)
                                  : "Öncelik belirlenmedi"}
                              </span>
                              <span className="cell-secondary">
                                Müşteri: {requestLabel(r.customer_urgency)}
                              </span>
                            </td>
                            <td>
                              <span className={`badge ${r.status.toLowerCase()}`}>{requestLabel(r.status)}</span>
                            </td>
                            <td>
                              <button
                                className="icon-button"
                                aria-label={`${r.reference} talebini aç`}
                                onClick={() => setSelected(r.id)}
                              >
                                <ChevronRight size={18} />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {!requests.length && (
                      <div className="empty">
                        Bu görünümde eşleşen servis talebi yok.
                      </div>
                    )}
                  </div>
                  <footer className="table-footer">
                    <span>
                      {requests.length} eşleşen talep
                      {page === "overview" && requests.length > 6
                        ? " · Son 6 kayıt gösteriliyor"
                        : ""}
                    </span>
                    <span>
                      <span className="tiny-dot" />
                      Operasyonel kayıtlardan
                    </span>
                  </footer>
                </section>
              )}
              {page === "machines" && (
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h2>
                        {customer
                          ? "Your installed equipment"
                          : "Installed equipment"}
                      </h2>
                      <p>
                        Machines are linked to a customer, facility, and model.
                      </p>
                    </div>
                    <Factory size={22} />
                  </div>
                  <div className="table-toolbar">
                    <label className="search registry-search">
                      <Search size={16} />
                      <input
                        aria-label="Search machines"
                        placeholder="Search equipment, model or facility…"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="machine-grid">
                    {data.machines
                      ?.filter((m: Row) =>
                        `${m.asset_tag} ${m.model} ${m.site} ${m.serial_number}`
                          .toLowerCase()
                          .includes(query.toLowerCase()),
                      )
                      .map((m: Row) => (
                        <article className="machine-card" key={m.id}>
                          <div className="machine-card-top">
                            <Factory size={28} />
                            <Badge value={m.active ? "ACTIVE" : "INACTIVE"} />
                          </div>
                          <h2>{m.asset_tag}</h2>
                          <p>{m.model}</p>
                          <dl>
                            <dt>Customer</dt>
                            <dd>{m.customer}</dd>
                            <dt>Facility</dt>
                            <dd>{m.site}</dd>
                            <dt>Serial number</dt>
                            <dd>{m.serial_number}</dd>
                          </dl>
                          {m.active && (
                            <button
                              className="secondary full"
                              onClick={() => {
                                setRequestMachineId(m.id);
                                setCreate(true);
                              }}
                            >
                              Report a service issue
                              <ArrowRight size={16} />
                            </button>
                          )}
                        </article>
                      ))}
                  </div>
                  {!data.machines?.length && (
                    <div className="empty">No machines registered.</div>
                  )}
                </section>
              )}
              {page === "orders" && (
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h2>Work order register</h2>
                      <p>
                        Accepted service requests, validated appointments, and
                        verified service outcomes.
                      </p>
                    </div>
                    <Wrench size={22} />
                  </div>
                  <div className="table-toolbar">
                    <Field name="Work order state">
                      <select
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                      >
                        {[
                          "ALL",
                          "OPEN",
                          "SCHEDULED",
                          "IN_SERVICE",
                          "AWAITING_REVIEW",
                          "FOLLOW_UP_REQUIRED",
                          "CLOSED",
                          "ON_HOLD",
                          "CANCELLED",
                        ].map((state) => (
                          <option key={state} value={state}>
                            {label(state)}
                          </option>
                        ))}
                      </select>
                    </Field>
                    <label className="search">
                      <Search size={16} />
                      <input
                        aria-label="Search work orders"
                        placeholder="Search order, machine or issue…"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>WORK ORDER</th>
                          <th>REQUEST</th>
                          <th>MACHINE</th>
                          <th>PRIORITY</th>
                          <th>STATUS</th>
                          <th />
                        </tr>
                      </thead>
                      <tbody>
                        {visibleOrders.map((o: Row) => (
                          <tr key={o.id}>
                            <td>
                              <strong>{o.reference}</strong>
                            </td>
                            <td>
                              <button
                                className="record-link"
                                onClick={() => setSelected(o.request_id)}
                              >
                                {o.request.reference}
                              </button>
                              <span className="cell-secondary">
                                {o.request.summary}
                              </span>
                            </td>
                            <td>{o.request.machine}</td>
                            <td>{label(o.request.manager_priority)}</td>
                            <td>
                              <Badge value={o.status} />
                            </td>
                            <td>
                              <button
                                className="text-button"
                                onClick={() => setSelected(o.request_id)}
                              >
                                Details
                                <ChevronRight size={15} />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {!data.orders?.length && (
                      <div className="empty">
                        <Wrench />
                        <h3>No work orders yet</h3>
                        <p>
                          An accepted service request creates its linked work
                          order.
                        </p>
                      </div>
                    )}
                  </div>
                </section>
              )}
              {customer && page === "orders" && <CustomerFeedback />}
              {page === "users" && administrator && (
                <UserManagement currentUserId={user.id} onIdentityChange={(name, requiresSignIn) => {
                  if (requiresSignIn) { setUser(null); setData({}); setPage("overview"); }
                  else setUser({ ...user, name });
                }} />
              )}
              {page === "catalog" && administrator && (
                <Catalog data={data} refresh={refresh} />
              )}
            </>
          )}
          <footer className="page-footer">
            <span>
              WorkBalance AI <span> / </span> Intelligent field service
              management
            </span>
            <span>Phase 3 · Dispatch & service execution</span>
          </footer>
        </div>
      </main>
      {create && (
        <Modal
          title="Yeni servis talebi"
          locale="tr"
          size="wide"
          description={
            customer
              ? "Makineye özel değerlendirme ve talep bilgileri"
              : "Müşteri adına servis talebi oluşturun."
          }
          close={() => setCreate(false)}
        >
          <RequestForm
            machines={data.machines || []}
            initialMachineId={requestMachineId}
            canDraft={customer}
            onSuccess={(record) => {
              setCreate(false);
              refresh(record.status === 'DRAFT' ? 'Taslak kaydedildi.' : 'Talep yönetici incelemesine gönderildi.');
            }}
          />
        </Modal>
      )}
      {selected !== null && (
        <Modal
          title="Talep ayrıntıları"
          locale="tr"
          size="wide"
          close={() => setSelected(null)}
        >
          <RequestDetail
            id={selected}
            canReview={!customer}
            refresh={refresh}
            onOpenOrder={(id) => {
              setSelected(null);
              setFocusOrder(id);
              navigate("dispatch");
            }}
          />
        </Modal>
      )}
    </div>
  );
}
function Stat({
  title,
  value,
  description,
  icon,
  accent = false,
}: {
  title: string;
  value?: number;
  description: string;
  icon: ReactNode;
  accent?: boolean;
}) {
  return (
    <section className={`stat ${accent ? "accent" : ""}`}>
      <div>
        <span>{title}</span>
        {icon}
      </div>
      <strong>{value ?? "—"}</strong>
      <p>{description}</p>
    </section>
  );
}
