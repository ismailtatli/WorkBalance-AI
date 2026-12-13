import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Check,
  ClipboardList,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { api, send, label, type Row, type User } from "../api";
import { Badge, ErrorMessage, Field, Modal } from "../components";
import HolidayCalendar from './HolidayCalendar';

const methods = [
  "B1_FIRST_FEASIBLE",
  "B2_NEAREST_ELIGIBLE",
  "B3_EARLIEST_FEASIBLE",
  "B4_CP_SAT",
];
const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
const unresolved = [
  "PARTS_REQUIRED",
  "SPECIALIST_REQUIRED",
  "ACCESS_BLOCKED",
  "FAULT_NOT_REPRODUCED",
  "SAFETY_CONCERN",
];
import { formatTime } from "./fieldTime";
import Configuration from "./DispatchConfiguration";
import RunDetail from "./DispatchRun";
import VisitDetail from "./ServiceVisit";
export default function Scheduling({
  page,
  user,
  revision,
  onNotice,
  onNavigate,
  focusOrder,
  onClearFocus,
}: {
  page: string;
  user: User;
  revision: number;
  onNotice: (s: string) => void;
  onNavigate: (s: string) => void;
  focusOrder?: number | null;
  onClearFocus?: () => void;
}) {
  const staff = user.role !== "TECHNICIAN";
  const [data, setData] = useState<Row>({}),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [refresh, setRefresh] = useState(0),
    [busy, setBusy] = useState(false);
  const [selection, setSelection] = useState<number[]>([]),
    [method, setMethod] = useState("B4_CP_SAT"),
    [automatic, setAutomatic] = useState(true);
  const [modal, setModal] = useState<{ kind: string; record?: Row } | null>(
      null,
    ),
    [run, setRun] = useState<Row | null>(null),
    [visit, setVisit] = useState<Row | null>(null);
  const [statusFilter, setStatusFilter] = useState("ALL"),
    [query, setQuery] = useState("");
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      api<Row[]>("/technicians"),
      api<Row[]>("/skills"),
      api<Row[]>("/visits"),
      ...(staff
        ? [
            api<Row[]>("/scheduling/orders"),
            api<Row[]>("/dispatch/runs"),
            api<Row[]>("/travel-matrices"),
            api<Row[]>("/models"),
            api<Row[]>("/sites"),
            api<Row[]>("/technician-users"),
            api<Row[]>("/scheduling/qualification-attention"),
          ]
        : []),
    ])
      .then(
        ([
          technicians,
          skills,
          visits,
          orders = [],
          runs = [],
          matrices = [],
          models = [],
          sites = [],
          accounts = [],
          qualificationAttention = [],
        ]) => {
          if (active)
            setData({
              technicians,
              skills,
              visits,
              orders,
              runs,
              matrices,
              models,
              sites,
              accounts,
              qualificationAttention,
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
  }, [revision, refresh, staff, page]);
  useEffect(() => {
    setStatusFilter("ALL");
    setQuery("");
  }, [page]);
  function saved(message: string) {
    setModal(null);
    setRefresh((v) => v + 1);
    onNotice(message);
  }
  async function action(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function dispatch() {
    await action(async () => {
      const result = await api(
        "/dispatch/runs",
        send("POST", {
          work_order_ids: selection,
          method,
          automatic_booking: automatic,
        }),
      );
      setRun(result);
      setRefresh((v) => v + 1);
      onNotice(
        automatic
          ? "Dispatch completed; validated booking results are available."
          : "Comparison completed. Proposals have not been booked.",
      );
      setSelection([]);
    });
  }
  const orders: Row[] = (data.orders || []).filter(
      (o: Row) => !focusOrder || o.id === focusOrder,
    ),
    visits: Row[] = data.visits || [];
  const filteredVisits = visits.filter(
    (v) =>
      (!focusOrder || v.work_order.id === focusOrder) &&
      (statusFilter === "ALL" || v.status === statusFilter) &&
      `${v.work_order.reference} ${v.machine} ${v.technician} ${v.site}`
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  if (loading && !data.technicians)
    return (
      <section className="panel empty" role="status">
        Loading live field service data…
      </section>
    );
  return (
    <div className="scheduling">
      <ErrorMessage message={error} />
      {focusOrder && (
        <div className="notice" role="status">
          Focused work order:{" "}
          {data.orders?.find((o: Row) => o.id === focusOrder)?.reference ||
            `#${focusOrder}`}
          <button className="text-button" onClick={onClearFocus}>
            Show all work orders
          </button>
        </div>
      )}
      <div className="scheduling-actions">
        <span className="help">
          SYNTHETIC DATA ·{" "}
          {staff
            ? "Current operational database"
            : "Your assigned service records"}
        </span>
        <button
          className="text-button"
          onClick={() => setRefresh((v) => v + 1)}
          disabled={loading}
        >
          <RefreshCw size={14} />
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>
      {staff && !!data.qualificationAttention?.length && (
        <section className="panel" aria-label="Qualification review">
          <div className="panel-heading">
            <div>
              <h2>Onaylı rezervasyonlar inceleme gerektiriyor</h2>
              <p>
                Güncel yeterlilik, çalışma saati, konum veya yol bilgileri bu
                ziyaretleri karşılamıyor. Kaynak kaydını inceleyin veya rezervasyonu
                iptal ederek takip ziyareti planlayın.
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>BOOKING / ORDER</th>
                  <th>TECHNICIAN</th>
                  <th>REVIEW REASON</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.qualificationAttention.map((row: Row) => (
                  <tr key={row.booking_id}>
                    <td>
                      Booking #{row.booking_id}
                      <span className="cell-secondary">
                        {row.visit.work_order.reference} · {row.visit.machine}
                      </span>
                    </td>
                    <td>{row.visit.technician}</td>
                    <td>
                      {(row.reason_messages || row.reasons.map((reason: string) => label(reason))).join(" ")}
                      <span className="cell-secondary">
                        Kontrol edilen bitiş: {formatTime(row.required_until, row.visit.site_timezone)}
                      </span>
                    </td>
                    <td>
                      <button className="text-button" onClick={() => setVisit(row.visit)}>
                        Review booking
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {["dispatch", "exceptions"].includes(page) && staff && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>
                {page === "exceptions"
                  ? "Scheduling exceptions"
                  : "Intelligent dispatch board"}
              </h2>
              <p>
                Today and the next business day · 15-minute slots · All booking
                proposals are independently validated.
              </p>
            </div>
            <div className="button-row">
              <button
                className="secondary"
                onClick={() => setModal({ kind: "locations" })}
              >
                Site locations
              </button>
              <button
                className="secondary"
                onClick={() => setModal({ kind: "matrix" })}
              >
                Travel matrix
              </button>
            </div>
          </div>
          {page === "dispatch" && (
            <div className="dispatch-controls">
              <Field name="Dispatch method">
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value)}
                >
                  {methods.map((m) => (
                    <option key={m} value={m}>
                      {label(m)}
                    </option>
                  ))}
                </select>
              </Field>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={automatic}
                  onChange={(e) => setAutomatic(e.target.checked)}
                />
                Automatically book validated selections
              </label>
              <button
                className="primary"
                onClick={dispatch}
                disabled={busy || !selection.length || selection.length > 10}
              >
                {busy
                  ? "Evaluating…"
                  : `Dispatch ${selection.length || "selected"} order${selection.length === 1 ? "" : "s"}`}
                <ArrowRight size={15} />
              </button>
            </div>
          )}
          <div
            className="table-scroll"
            role="region"
            aria-label="Work order schedule"
            tabIndex={0}
          >
            <table
              className={page === "dispatch" ? "dispatch-orders" : undefined}
            >
              <thead>
                <tr>
                  {page === "dispatch" && <th>SELECT</th>}
                  <th>WORK ORDER / MACHINE</th>
                  <th>PRIORITY</th>
                  <th>SERVICE WINDOW</th>
                  <th>STATE / EXCEPTION</th>
                  <th>ACTION</th>
                </tr>
              </thead>
              <tbody>
                {orders
                  .filter((o) => page !== "exceptions" || o.scheduling_reason)
                  .map((o) => (
                    <tr key={o.id}>
                      {page === "dispatch" && (
                        <td>
                          <input
                            aria-label={`Select ${o.reference}`}
                            type="checkbox"
                            disabled={
                              !["OPEN", "FOLLOW_UP_REQUIRED"].includes(o.status)
                            }
                            checked={selection.includes(o.id)}
                            onChange={(e) =>
                              setSelection(
                                e.target.checked
                                  ? [...selection, o.id]
                                  : selection.filter((id) => id !== o.id),
                              )
                            }
                          />
                        </td>
                      )}
                      <td>
                        <strong>{o.reference}</strong>
                        <span className="cell-secondary">
                          {o.machine} · {o.summary}
                        </span>
                      </td>
                      <td>{label(o.manager_priority)}</td>
                      <td>
                        {formatTime(o.appointment_start, o.site.timezone)}
                        <span className="cell-secondary">
                          Until {formatTime(o.appointment_end, o.site.timezone)}{" "}
                          · {o.duration_minutes} min · {o.site.timezone}
                        </span>
                      </td>
                      <td>
                        <Badge value={o.status} />
                        {o.scheduling_reason && (
                          <span className="cell-secondary exception-code">
                            {o.scheduling_reason}
                          </span>
                        )}
                      </td>
                      <td className="order-actions">
                        {["OPEN", "FOLLOW_UP_REQUIRED"].includes(o.status) && (
                          <button
                            className="text-button"
                            onClick={() =>
                              setModal({ kind: "plan", record: o })
                            }
                          >
                            Plan & auto-dispatch
                            <ArrowRight size={14} />
                          </button>
                        )}
                        {!["CLOSED", "CANCELLED", "AWAITING_REVIEW"].includes(
                          o.status,
                        ) && (
                          <button
                            className="text-button danger"
                            onClick={() =>
                              setModal({ kind: "cancel", record: o })
                            }
                          >
                            Cancel order
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          {!orders.filter((o) => page !== "exceptions" || o.scheduling_reason)
            .length && (
            <div className="empty">
              {page === "exceptions"
                ? "No scheduling exceptions."
                : "Accept a service request to create a work order."}
            </div>
          )}
          {page === "dispatch" && (
            <div className="panel-heading">
              <p>
                Current matrix:{" "}
                {data.matrices?.[0]?.version ||
                  "Missing — publish travel data before dispatch."}{" "}
                · Travel cost is estimated inbound + outbound minutes plus
                existing daily service workload.
              </p>
            </div>
          )}
        </section>
      )}
      {page === "dispatch" && staff && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Dispatch history</h2>
              <p>
                Versioned input evidence, solver stages, baseline comparisons,
                and exclusion reasons.
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>RUN</th>
                  <th>METHOD</th>
                  <th>SOLVER STATUS</th>
                  <th>POLICY</th>
                  <th>CREATED</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.runs?.map((r: Row) => (
                  <tr key={r.id}>
                    <td>Run #{r.id}</td>
                    <td>{label(r.method)}</td>
                    <td>
                      <Badge value={r.solver_status} />
                      {r.fallback_used && (
                        <span className="cell-secondary">
                          Safe deterministic fallback used
                        </span>
                      )}
                    </td>
                    <td>{r.policy_version}</td>
                    <td>{formatTime(r.created_at)}</td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() =>
                          action(async () =>
                            setRun(await api(`/dispatch/runs/${r.id}`)),
                          )
                        }
                      >
                        Inspect run
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!data.runs?.length && (
              <div className="empty">No dispatch runs yet.</div>
            )}
          </div>
        </section>
      )}
      {page === "results" && staff && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Automatic booking results</h2>
              <p>
                Only bookings committed through the independent validator appear
                here.
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>BOOKING / ORDER</th>
                  <th>TECHNICIAN</th>
                  <th>APPOINTMENT</th>
                  <th>BOOKING STATE</th>
                  <th>VISIT STATE</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visits.map((v) => (
                  <tr key={v.id}>
                    <td>
                      Booking #{v.booking.id}
                      <span className="cell-secondary">
                        {v.work_order.reference} · {v.machine}
                      </span>
                    </td>
                    <td>{v.technician}</td>
                    <td>
                      {formatTime(v.booking.starts_at, v.site_timezone)}
                      <span className="cell-secondary">{v.site_timezone}</span>
                    </td>
                    <td>
                      <Badge value={v.booking.status} />
                    </td>
                    <td>
                      <Badge value={v.status} />
                    </td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() => setVisit(v)}
                      >
                        View visit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!visits.length && (
              <div className="empty">
                No automatic bookings have been confirmed.
              </div>
            )}
          </div>
        </section>
      )}
      {page === "technicians" && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Technician skills & certifications</h2>
              <p>
                Role access and verified machine competence are evaluated
                separately.
              </p>
            </div>
            {staff && (
              <div className="button-row">
                <button
                  className="secondary"
                  onClick={() => setModal({ kind: "skill" })}
                >
                  Add skill
                </button>
                <button
                  className="primary"
                  onClick={() => setModal({ kind: "profile" })}
                >
                  <Plus size={15} />
                  Technician profile
                </button>
              </div>
            )}
          </div>
          <div className="technician-list">
            {data.technicians?.map((t: Row) => (
              <article className="technician-record" key={t.id}>
                <div className="technician-heading">
                  <div>
                    <h3>{t.name}</h3>
                    <p>
                      {t.home_location ||
                        t.base_location ||
                        "Base location missing"}{" "}
                      · {t.service_region || "Region missing"} · {t.timezone}
                    </p>
                  </div>
                  {staff && (
                    <div className="button-row">
                      <button
                        className="text-button"
                        onClick={() => setModal({ kind: "profile", record: t })}
                      >
                        Edit profile
                      </button>
                      <button
                        className="secondary"
                        onClick={() =>
                          setModal({ kind: "certificate", record: t })
                        }
                      >
                        Manage competency
                      </button>
                    </div>
                  )}
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>SKILL</th>
                        <th>LEVEL</th>
                        <th>VERIFICATION</th>
                        <th>CERTIFICATE</th>
                        <th>VALID UNTIL</th>
                      </tr>
                    </thead>
                    <tbody>
                      {t.skills.map((s: Row) => (
                        <tr key={s.skill_id}>
                          <td>{s.name}</td>
                          <td>{s.level} / 5</td>
                          <td>
                            <Badge
                              value={
                                s.verified_by && s.verified_at
                                  ? "VERIFIED"
                                  : "UNVERIFIED"
                              }
                            />
                          </td>
                          <td>{s.certification || "Missing"}</td>
                          <td>
                            {formatTime(s.valid_until, t.timezone)}
                            {s.valid_until &&
                              new Date(s.valid_until) < new Date() && (
                                <span className="exception-code">Expired</span>
                              )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!t.skills.length && (
                    <p className="empty">No verified competency claims.</p>
                  )}
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      {page === "availability" && (
        <section className="panel">
          {staff && <HolidayCalendar onSaved={saved} />}
          <div className="panel-heading">
            <div>
              <h2>Technician availability</h2>
              <p>
                Bookable intervals are checked alongside the weekly work
                schedule and leave. All times use the technician timezone.
              </p>
            </div>
          </div>
          <div className="technician-list">
            {data.technicians?.map((t: Row) => (
              <article className="technician-record" key={t.id}>
                <div className="technician-heading">
                  <div>
                    <h3>{t.name}</h3>
                    <p>
                      {t.timezone} ·{" "}
                      {Object.entries(t.work_hours)
                        .map(
                          ([day, hours]) =>
                            `${weekdays[Number(day)].slice(0, 3)} ${(hours as string[]).join("–")}${(hours as string[])[1] < (hours as string[])[0] ? ' (+1 gün)' : ''}`,
                        )
                        .join(" · ") || "Working schedule not configured"}
                    </p>
                    <p>Tatil çalışma onayı: {(t.holiday_work_dates || []).join(', ') || 'Yok'}</p>
                  </div>
                  {staff && (
                    <div className="button-row">
                      <button
                        className="secondary"
                        onClick={() =>
                          setModal({ kind: "availability", record: t })
                        }
                      >
                        Add availability
                      </button>
                      <button
                        className="secondary"
                        onClick={() => setModal({ kind: "leave", record: t })}
                      >
                        Record leave
                      </button>
                    </div>
                  )}
                </div>
                <div className="interval-grid">
                  <div>
                    <h3>Bookable intervals</h3>
                    {t.availability.map((a: Row) => (
                      <div className="interval" key={a.id}>
                        <span>
                          {formatTime(a.starts_at, t.timezone)} →{" "}
                          {formatTime(a.ends_at, t.timezone)}
                        </span>
                        {staff && (
                          <button
                            className="text-button danger"
                            disabled={busy}
                            onClick={() =>
                              action(async () => {
                                await api(`/availability/${a.id}`, {
                                  method: "DELETE",
                                });
                                saved("Availability removed and audited.");
                              })
                            }
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    ))}
                    {!t.availability.length && (
                      <p className="help">No bookable availability.</p>
                    )}
                  </div>
                  <div>
                    <h3>Leave</h3>
                    {t.leave.map((a: Row) => (
                      <div className="interval" key={a.id}>
                        <span>
                          {formatTime(a.starts_at, t.timezone)} →{" "}
                          {formatTime(a.ends_at, t.timezone)}
                          <small>{a.reason}</small>
                        </span>
                        {staff && (
                          <button
                            className="text-button danger"
                            disabled={busy}
                            onClick={() =>
                              action(async () => {
                                await api(`/leave/${a.id}`, {
                                  method: "DELETE",
                                });
                                saved("Leave removed and audited.");
                              })
                            }
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    ))}
                    {!t.leave.length && (
                      <p className="help">No recorded leave.</p>
                    )}
                  </div>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      {["visits", "schedule"].includes(page) && (
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>
                {staff
                  ? "Visit verification & follow-up"
                  : "My service schedule"}
              </h2>
              <p>
                {staff
                  ? "Review submitted evidence, return corrections, or verify the outcome. Unresolved work remains under its original order."
                  : "Only visits assigned to your technician profile appear here."}
              </p>
            </div>
          </div>
          <div className="table-toolbar">
            <Field name="Visit status">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                {[
                  "ALL",
                  "SCHEDULED",
                  "TRAVELING",
                  "ON_SITE",
                  "SUBMITTED",
                  "RETURNED",
                  "VERIFIED",
                  "CANCELLED",
                ].map((s) => (
                  <option key={s} value={s}>
                    {label(s)}
                  </option>
                ))}
              </select>
            </Field>
            <label className="search">
              <input
                aria-label="Search visits"
                value={query}
                placeholder="Search order or machine…"
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
          </div>
          <div className="table-scroll">
            <table className={!staff ? "technician-visits" : undefined}>
              <thead>
                <tr>
                  <th>ORDER / MACHINE</th>
                  {staff && <th>TECHNICIAN</th>}
                  <th>APPOINTMENT</th>
                  <th>SITE</th>
                  <th>VISIT STATE</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filteredVisits.map((v) => (
                  <tr key={v.id}>
                    <td data-label="Work order / equipment">
                      <strong>{v.work_order.reference}</strong>
                      <span className="cell-secondary">
                        {v.machine} · {v.summary}
                      </span>
                    </td>
                    {staff && <td>{v.technician}</td>}
                    <td data-label="Appointment">
                      {formatTime(v.booking.starts_at, v.site_timezone)}
                      <span className="cell-secondary">
                        {formatTime(v.booking.ends_at, v.site_timezone)} ·{" "}
                        {v.site_timezone}
                      </span>
                    </td>
                    <td data-label="Facility">{v.site}</td>
                    <td data-label="Visit status">
                      <Badge value={v.status} />
                    </td>
                    <td>
                      <button
                        className="text-button"
                        onClick={() => setVisit(v)}
                      >
                        {staff && v.status === "SUBMITTED"
                          ? "Review visit"
                          : "Open visit"}
                        <ArrowRight size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!filteredVisits.length && (
              <div className="empty">
                <ClipboardList />
                <h3>No visits in this view</h3>
                <p>
                  {staff
                    ? "Accepted work needs a validated booking before a service visit is created."
                    : "A confirmed assignment will appear here automatically."}
                </p>
              </div>
            )}
          </div>
        </section>
      )}
      {modal && (
        <Modal
          title={
            {
              plan: "Confirm service planning",
              cancel: "Cancel work order",
              profile: "Teknisyen çalışma profili",
              certificate: "Skills & certification",
              availability: "Uygunluk aralığı ekle",
              leave: "Teknisyen izni kaydet",
              skill: "Add machine skill",
              locations: "Site location settings",
              matrix: "Publish directed travel matrix",
            }[modal.kind] || "Manage scheduling"
          }
          close={() => setModal(null)}
          locale={['profile', 'availability', 'leave'].includes(modal.kind) ? 'tr' : 'en'}
        >
          <Configuration
            kind={modal.kind}
            record={modal.record}
            data={data}
            onSave={(message, result) => {
              saved(message);
              if (result) setRun(result);
            }}
          />
        </Modal>
      )}
      {run && (
        <Modal title={`Dispatch run #${run.id}`} close={() => setRun(null)}>
          <RunDetail
            run={run}
            data={data}
            onOverride={async (id, note) => {
              await api(
                `/dispatch/candidates/${id}/override`,
                send("POST", { note }),
              );
              setRun(await api(`/dispatch/runs/${run.id}`));
              setRefresh((v) => v + 1);
              onNotice(
                "Manager selection was independently validated and booked.",
              );
            }}
          />
        </Modal>
      )}
      {visit && (
        <Modal
          title={`Service visit #${visit.id}`}
          description={`${visit.work_order.reference} · ${visit.machine}`}
          close={() => setVisit(null)}
        >
          <VisitDetail
            initial={visit}
            staff={staff}
            onChange={(value) => {
              setVisit(value);
              setRefresh((v) => v + 1);
              onNotice(value.id !== visit.id ? 'Atama değişikliği kaydedildi; eski rezervasyon geçmişi korundu.' : "Service activity recorded and audited.");
            }}
            onFollowup={(orderId) => {
              setVisit(null);
              action(async () => {
                const current = await api<Row[]>("/scheduling/orders");
                const order = current.find((o) => o.id === orderId);
                if (!order || order.status !== "FOLLOW_UP_REQUIRED")
                  throw new Error("İş emri artık takip planlamasına uygun değil. Listeyi yenileyin.");
                setModal({ kind: "plan", record: order });
              });
            }}
          />
        </Modal>
      )}
    </div>
  );
}
