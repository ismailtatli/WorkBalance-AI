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

import { TableScroll, Badge, ErrorMessage, Field } from "./components";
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
import {installValidation, number} from './locale';
import {ApiError} from './api';

function Login({ onLogin, message }: { onLogin: (user: User) => void; message?: string }) {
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
        <span className="eyebrow">BAĞLANTILI SAHA SERVİSİ.</span>
        <h1>
          Her servis kararında
          <br />
          netlik.
        </h1>
        <p>
          İlk arıza bildiriminden incelenmiş iş emrine kadar makinelerinizi, müşterilerinizi ve servis operasyonlarınızı tek yerde izleyin.
        </p>
        <div className="login-flow">
          <span>
            <Factory />
            Makine
          </span>
          <ChevronRight />
          <span>
            <ClipboardList />
            Talep
          </span>
          <ChevronRight />
          <span>
            <Wrench />
            İş emri
          </span>
        </div>
        <div className="login-footer">
          <ShieldCheck size={18} /> Rol tabanlı erişim · Müşteri verilerinin ayrılığı · Denetlenebilir kararlar
        </div>
      </div>
      <div className="login-form">
        <div className="login-box">
          <span className="eyebrow">OPERASYON ÇALIŞMA ALANINIZ</span>
          <h2>Hoş geldiniz</h2>
          <p>WorkBalance AI uygulamasına devam etmek için giriş yapın.</p>
          {message && <p role="status">{message}</p>}
          <form onSubmit={submit}>
            <Field name="E-posta adresi">
              <input
                autoFocus
                required
                type="email"
                name="email"
                autoComplete="username"
                placeholder="kullanici@kurum.com"
              />
            </Field>
            <Field name="Parola">
              <input
                required
                type="password"
                name="password"
                autoComplete="current-password"
              />
            </Field>
            <ErrorMessage message={error} />
            <button className="primary full" disabled={busy}>
              {busy ? "Giriş yapılıyor…" : "Giriş yap"}
              <ArrowRight size={17} />
            </button>
          </form>
          <div className="demo-note">
            <span className="tiny-dot" />
            Geliştirme ortamı
            <p>
              Demo hesaplarında sentetik veriler kullanılır. Giriş bilgileri projenin README dosyasındadır.
            </p>
          </div>
        </div>
        <small>WorkBalance AI · Saha servisi</small>
      </div>
    </main>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null),
    [initializing, setInitializing] = useState(true);
  const [sessionMessage, setSessionMessage] = useState('');
  useEffect(() => installValidation(document), []);
  useEffect(() => {
    const expired = () => {
      setUser(null); setData({}); setSelected(null); setCreate(false); setMobile(false); setPage('overview'); setError(''); setNotice('');
      setFocusOrder(null); setQuery(''); setFilter('ALL'); setRequestMachineId(null);
      setSessionMessage('Oturumunuz sona erdi. Yeniden giriş yapın.');
    };
    window.addEventListener('wb-session-expired', expired);
    return () => window.removeEventListener('wb-session-expired', expired);
  }, []);
  const [focusOrder, setFocusOrder] = useState<number | null>(null);
  const [page, setPage] = useState("overview"),
    [mobile, setMobile] = useState(false);
  const sidebar = useRef<HTMLElement>(null);
  const menuToggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!user) { if (mobile) setMobile(false); return; }
    if (!mobile) return;
    const items = () => Array.from(sidebar.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') || []);
    (sidebar.current?.querySelector<HTMLButtonElement>('.nav-link.active') || items()[0])?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); setMobile(false); }
      if (event.key === 'Tab') {
        const controls = items(), first = controls[0], last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    const resize = () => { if (window.innerWidth > 700) setMobile(false); };
    document.addEventListener('keydown', keydown);
    window.addEventListener('resize', resize);
    return () => {
      document.removeEventListener('keydown', keydown);
      window.removeEventListener('resize', resize);
      document.body.style.overflow = previousOverflow;
      menuToggle.current?.focus();
    };
  }, [mobile, user?.id]);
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
      .catch((e) => {if (!(e instanceof ApiError && e.status === 401)) setSessionMessage(e.message);})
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
    return <div className="loading-screen">Çalışma alanınıza bağlanılıyor…</div>;
  if (!user)
    return (
      <Login
        message={sessionMessage}
        onLogin={(u) => {
          setSessionMessage('');
          setUser(u);
          if (u.role === "TECHNICIAN") setPage("schedule");
        }}
      />
    );
  const requests: Row[] = (data.requests || []).filter(
    (r: Row) =>
      `${r.reference} ${r.summary} ${r.customer} ${r.machine}`
        .toLocaleLowerCase("tr-TR")
        .includes(query.toLocaleLowerCase("tr-TR")) &&
      (filter === "ALL" || r.status === filter),
  );
  const titles: Record<string, string> = {
    overview: customer ? "Servis özeti" : "Operasyon özeti",
    requests: "Servis talepleri",
    machines: "Makine kayıtları",
    orders: "İş emirleri",
    catalog: "Yönetim",
    users: "Kullanıcı yönetimi",
    dispatch: "Akıllı atama",
    results: "Otomatik rezervasyon sonuçları",
    exceptions: "Planlama istisnaları",
    technicians: "Beceriler ve sertifikalar",
    availability: "Teknisyen uygunluğu",
    visits: "Ziyaret doğrulama ve takip",
    schedule: "Servis takvimim",
    analytics: "Teknisyen analizi",
    "report-access": "Rapor erişim yönetimi",
  };
  const descriptions: Record<string, string> = {
    overview: customer
      ? "Ekipmanınızı izleyin, servis talep edin ve ekibinizin ilerlemesini takip edin."
      : "Gelen işleri önceliklendirin ve servis operasyonlarını yönetin.",
    requests:
      "Makineye özel servis taleplerini, ek bilgi yanıtlarını ve inceleme durumunu izleyin.",
    machines:
      "Kurulu ekipmanlar, tesis bilgileri ve makineye özel servis formları.",
    orders: "Kabulden doğrulanmış çözüme kadar izlenebilir tek kayıt.",
    dispatch:
      "Rezervasyondan önce doğrulanmış yetkinliği, uygunluğu ve tahmini yol sürelerini eşleştirin.",
    results:
      "Bağımsız rezervasyon doğrulamasından geçerek kaydedilen onaylı randevular.",
    exceptions:
      "Planlama bilgisi veya uygun kaynak bekleyen işleri inceleyin.",
    technicians:
      "Her atamanın arkasındaki teknisyenler, doğrulanmış yetkinlikler ve sertifikalar.",
    availability: "Çalışma takvimleri, rezervasyona uygun aralıklar ve onaylı izinler.",
    visits:
      "Servis kanıtlarını inceleyin, düzeltme isteyin ve sonraki adımı doğrulayın.",
    schedule:
      "Atamalarınız, tesis bilgileri ve servis raporlaması tek çalışma alanında.",
    analytics:
      "Açık formüller ve izlenebilir kaynak kanıtlarıyla betimleyici göstergeler.",
    catalog:
      "Müşteri hesaplarını, tesisleri, ekipmanları ve servis form şablonlarını yönetin.",
    users: "Kullanıcı hesaplarını, rolleri ve erişim durumunu yönetin.",
    "report-access":
      "Raporlama izinlerini açıkça tanımlayın ve teknisyen gizliliğini koruyun.",
  };
  const visibleOrders = (data.orders || []).filter(
    (o: Row) =>
      (filter === "ALL" || o.status === filter) &&
      `${o.reference} ${o.request.reference} ${o.request.machine} ${o.request.summary}`
        .toLocaleLowerCase("tr-TR")
        .includes(query.toLocaleLowerCase("tr-TR")),
  );
  const stats = data.stats;
  return (
    <div className="shell">
      <aside ref={sidebar} className={mobile ? "sidebar open" : "sidebar"}>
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
              ? (data.customers?.[0]?.name || "Müşteri")
                  .slice(0, 2)
                  .toLocaleUpperCase("tr-TR")
              : "WB"}
          </span>
          <div>
            <strong>
              {customer
                ? data.customers?.[0]?.name || "Müşteri çalışma alanı"
                : "Servis operasyonları"}
            </strong>
            <small>{label(user.role)} çalışma alanı</small>
          </div>
        </div>
        <span className="nav-label">ÇALIŞMA ALANI</span>
        <nav id="workspace-navigation" aria-label="Çalışma alanı menüsü">
          {(technician
            ? [
                ["schedule", Clock3, "Takvimim"],
                ["technicians", ShieldCheck, "Becerilerim"],
                ["availability", Clock3, "Uygunluğum"],
                ["analytics", Activity, "Analizlerim"],
              ]
            : [
                ["overview", LayoutDashboard, "Genel bakış"],
                ["requests", ClipboardList, "Servis talepleri"],
                ["machines", Factory, customer ? "Makinelerim" : "Makineler"],
                ["orders", Wrench, "İş emirleri"],
                ...(!customer
                  ? [
                      ["dispatch", Command, "Akıllı atama"],
                      ["results", Check, "Rezervasyon sonuçları"],
                      ["exceptions", ClipboardList, "Planlama istisnaları"],
                      ["technicians", ShieldCheck, "Beceriler ve sertifikalar"],
                      ["availability", Clock3, "Uygunluk"],
                      ["visits", Wrench, "Ziyaret doğrulama"],
                      ["analytics", Activity, "Teknisyen analizi"],
                    ]
                  : []),
                ...(administrator
                  ? [
                      ["catalog", Settings2, "Yönetim"],
                      ["users", ShieldCheck, "Kullanıcı yönetimi"],
                      ["report-access", ShieldCheck, "Rapor erişimi"],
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
                  <span className="nav-count">{number(stats.submitted)}</span>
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
            aria-label="Çıkış yap"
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
      <main className="main" inert={mobile}>
        <header className="topbar">
          <button
            ref={menuToggle}
            className="icon-button mobile-toggle"
            aria-label="Menüyü aç veya kapat"
            aria-expanded={mobile}
            aria-controls="workspace-navigation"
            onClick={() => setMobile(!mobile)}
          >
            <Menu />
          </button>
          <div className="breadcrumb">
            Çalışma alanı
            <ChevronRight size={14} />
            <strong>{titles[page]}</strong>
          </div>
          <div className="environment">
            <span className="tiny-dot" />
            Demo ortamı <span className="separator">/</span>{" "}
            <span>Sentetik işletme verileri</span>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <span className="eyebrow">
                {customer
                  ? "MÜŞTERİ PORTALI"
                  : technician
                    ? "TEKNİSYEN ÇALIŞMA ALANI"
                    : "SERVİS OPERASYONLARI"}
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
            <ShieldCheck size={14} /> Sentetik gösterim. Şirket adları bağlam için kullanılır; tüm tesisler, adresler, kişiler ve servis kayıtları kurgusaldır.
          </p>
          <ErrorMessage message={error} />
          {notice && (
            <div className="notice" role="status">
              <Check size={16} />
              {notice}
              <button
                aria-label="Bildirimi kapat"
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
              Güncel çalışma alanı verileri yükleniyor…
            </div>
          ) : (
            <>
              {page === "overview" && (
                <>
                  <div className="stats">
                    <Stat
                      title="İnceleme bekliyor"
                      value={stats?.submitted}
                      icon={<ClipboardList size={20} />}
                      description="Gönderilmiş servis talepleri"
                      accent
                    />
                    <Stat
                      title="Etkin iş emirleri"
                      value={stats?.open_work_orders}
                      icon={<Wrench size={20} />}
                      description="Servis veya doğrulama bekleyen iş emirleri"
                    />
                    <Stat
                      title="Kayıtlı makineler"
                      value={stats?.machines}
                      icon={<Factory size={20} />}
                      description={
                        customer
                          ? "Hesabınızdaki ekipmanlar"
                          : "Müşteri tesislerindeki ekipmanlar"
                      }
                    />
                  </div>
                  {!customer && stats?.work_order_status_counts && (
                    <div className="operations-strip">
                      <button onClick={() => navigate("visits")}>
                        <ShieldCheck size={18} />
                        <span>
                          <strong>
                            {number(stats.visit_status_counts?.SUBMITTED || 0)} ziyaret
                          </strong>
                          <small>Doğrulama bekliyor</small>
                        </span>
                        <ChevronRight size={15} />
                      </button>
                      <button onClick={() => navigate("exceptions")}>
                        <Clock3 size={18} />
                        <span>
                          <strong>{number(stats.scheduling_exceptions)} iş emri</strong>
                          <small>Planlama istisnaları</small>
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
                          {number(data.requests?.length || 0)}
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
                  <TableScroll label="Servis talebi listesi">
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
                  </TableScroll>
                  <footer className="table-footer">
                    <span>
                      {number(requests.length)} eşleşen talep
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
                          ? "Kurulu ekipmanlarınız"
                          : "Kurulu ekipmanlar"}
                      </h2>
                      <p>
                        Makineler müşteri, tesis ve model kayıtlarıyla ilişkilidir.
                      </p>
                    </div>
                    <Factory size={22} />
                  </div>
                  <div className="table-toolbar">
                    <label className="search registry-search">
                      <Search size={16} />
                      <input
                        aria-label="Makine ara"
                        placeholder="Ekipman, model veya tesis ara…"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="machine-grid">
                    {data.machines
                      ?.filter((m: Row) =>
                        `${m.asset_tag} ${m.model} ${m.site} ${m.serial_number}`
                          .toLocaleLowerCase("tr-TR")
                          .includes(query.toLocaleLowerCase("tr-TR")),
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
                            <dt>Müşteri</dt>
                            <dd>{m.customer}</dd>
                            <dt>Tesis</dt>
                            <dd>{m.site}</dd>
                            <dt>Seri numarası</dt>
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
                              Servis talebi oluştur
                              <ArrowRight size={16} />
                            </button>
                          )}
                        </article>
                      ))}
                  </div>
                  {!data.machines?.length && (
                    <div className="empty">Kayıtlı makine yok.</div>
                  )}
                </section>
              )}
              {page === "orders" && (
                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h2>İş emri kayıtları</h2>
                      <p>
                        Kabul edilen servis talepleri, doğrulanmış randevular ve servis sonuçları.
                      </p>
                    </div>
                    <Wrench size={22} />
                  </div>
                  <div className="table-toolbar">
                    <Field name="İş emri durumu">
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
                        aria-label="İş emri ara"
                        placeholder="İş emri, makine veya sorun ara…"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                    </label>
                  </div>
                  <TableScroll label="İş emri listesi">
                    <table>
                      <thead>
                        <tr>
                          <th>İŞ EMRİ</th>
                          <th>TALEP</th>
                          <th>MAKİNE</th>
                          <th>ÖNCELİK</th>
                          <th>DURUM</th>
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
                                Ayrıntılar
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
                        <h3>Henüz iş emri yok</h3>
                        <p>
                          Kabul edilen servis talebi için ilişkili iş emri oluşturulur.
                        </p>
                      </div>
                    )}
                  </TableScroll>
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
              WorkBalance AI <span> / </span> Akıllı saha servis yönetimi
            </span>
            <span>Atama ve servis yürütme</span>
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
      <strong>{value === undefined ? '—' : number(value)}</strong>
      <p>{description}</p>
    </section>
  );
}
