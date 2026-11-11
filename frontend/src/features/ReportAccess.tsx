import { useEffect, useState, type FormEvent } from "react";
import { api, send, type Row } from "../api";
import { Field, ErrorMessage, Badge } from "../components";
import { ShieldCheck, Plus } from "lucide-react";
export default function ReportAccess() {
  const [data, setData] = useState<Row | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [revision, setRevision] = useState(0),
    [notice, setNotice] = useState("");
  useEffect(() => {
    let active = true;
    api("/report-access")
      .then((value) => {
        if (active) setData(value);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [revision]);
  async function submit(e: FormEvent<HTMLFormElement>, kind: string) {
    e.preventDefault();
    const form = e.currentTarget;
    const values: Row = Object.fromEntries(new FormData(form));
    for (const key of ["user_id", "manager_id", "technician_id", "team_id"])
      if (key in values) values[key] = Number(values[key]);
    for (const key of ["can_read", "can_export", "can_view_evidence"])
      if (key in values) values[key] = values[key] === "true";
    setBusy(true);
    setError("");
    try {
      await api(
        "/report-access/" + kind,
        send(kind === "teams" ? "POST" : "PUT", values),
      );
      setNotice("Explicit reporting scope saved and audited.");
      setRevision((v) => v + 1);
      form.reset();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function revoke(path: string) {
    setBusy(true);
    setError("");
    try {
      await api(path, { method: "DELETE" });
      setNotice(
        "Reporting scope revoked. Existing snapshots now require a current valid grant.",
      );
      setRevision((v) => v + 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const account = (id: number) =>
    data?.accounts.find((a: Row) => a.id === id)?.name || `User #${id}`;
  const technician = (id: number) =>
    data?.technicians.find((a: Row) => a.id === id)?.name ||
    `Technician #${id}`;
  const team = (id: number) =>
    data?.teams.find((a: Row) => a.id === id)?.name || `Team #${id}`;
  return (
    <div className="analytics-workspace">
      <section className="privacy-strip">
        <ShieldCheck size={20} />
        <div>
          <strong>Explicit report permissions</strong>
          <p>
            Managing access does not grant private report visibility.
            Administrators need subject-specific grants; service managers need
            team membership.
          </p>
        </div>
      </section>
      <ErrorMessage message={error} />
      {notice && (
        <div className="notice" role="status">
          {notice}
        </div>
      )}
      {!data && !error && (
        <div className="panel empty" role="status">
          Loading report access settings…
        </div>
      )}
      {!data && error && (
        <section className="panel empty">
          <h2>Permission required</h2>
          <p>
            The explicit MANAGE_REPORT_ACCESS permission is required to manage
            these settings.
          </p>
        </section>
      )}
      {data && (
        <>
          <div className="access-form-grid">
            <section className="panel">
              <div className="panel-heading">
                <h2>Create service team</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "teams")}
              >
                <Field name="Team name">
                  <input name="name" required minLength={3} maxLength={120} />
                </Field>
                <button className="primary" disabled={busy}>
                  <Plus size={15} />
                  Create team
                </button>
              </form>
            </section>
            <section className="panel">
              <div className="panel-heading">
                <h2>Assign technician to a team</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "members")}
              >
                <Field name="Team technician">
                  <select name="technician_id" required>
                    {data.technicians.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field name="Technician team">
                  <select name="team_id" required>
                    {data.teams.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <button className="primary" disabled={busy}>
                  Assign technician
                </button>
              </form>
            </section>
          </div>
          <div className="access-form-grid">
            <section className="panel">
              <div className="panel-heading">
                <h2>Service manager team scope</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "managers")}
              >
                <Field name="Service manager">
                  <select name="manager_id" required>
                    {data.accounts
                      .filter((a: Row) => a.role === "SERVICE_MANAGER")
                      .map((a: Row) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                  </select>
                </Field>
                <Field name="Manager team">
                  <select name="team_id" required>
                    {data.teams.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <PermissionFields />
                <button className="primary" disabled={busy}>
                  Save manager scope
                </button>
              </form>
            </section>
            <section className="panel">
              <div className="panel-heading">
                <h2>Explicit administrator subject grant</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "administrator-grants")}
              >
                <Field name="Administrator">
                  <select name="user_id" required>
                    {data.accounts
                      .filter((a: Row) => a.role === "ADMINISTRATOR")
                      .map((a: Row) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                  </select>
                </Field>
                <Field name="Report subject">
                  <select name="technician_id" required>
                    {data.technicians.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field name="Read private reports">
                  <select name="can_read" defaultValue="false">
                    <option value="false">Not granted / revoke</option>
                    <option value="true">Explicitly granted</option>
                  </select>
                </Field>
                <PermissionFields />
                <Field name="Grant reason">
                  <textarea
                    name="reason"
                    required
                    minLength={10}
                    maxLength={1000}
                  />
                </Field>
                <button className="primary" disabled={busy}>
                  Record explicit grant
                </button>
              </form>
            </section>
          </div>
          <section className="panel">
            <div className="panel-heading">
              <h2>Current reporting scope</h2>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>ACCOUNT / TECHNICIAN</th>
                    <th>TEAM / SUBJECT</th>
                    <th>REPORT READ</th>
                    <th>EVIDENCE / EXPORT</th>
                    <th>ACTION</th>
                  </tr>
                </thead>
                <tbody>
                  {data.managers.map((r: Row) => (
                    <tr key={`m${r.manager_id}-${r.team_id}`}>
                      <td>{account(r.manager_id)}</td>
                      <td>{team(r.team_id)}</td>
                      <td>
                        <Badge value="GRANTED" />
                      </td>
                      <td>
                        {r.can_view_evidence ? "Evidence" : "No evidence"} ·{" "}
                        {r.can_export ? "Export" : "No export"}
                      </td>
                      <td>
                        <button
                          className="text-button danger"
                          disabled={busy}
                          onClick={() =>
                            revoke(
                              `/report-access/managers/${r.manager_id}/teams/${r.team_id}`,
                            )
                          }
                        >
                          Revoke manager scope
                        </button>
                      </td>
                    </tr>
                  ))}
                  {data.members.map((r: Row) => (
                    <tr key={`t${r.technician_id}-${r.team_id}`}>
                      <td>{technician(r.technician_id)}</td>
                      <td>{team(r.team_id)}</td>
                      <td>Subject membership</td>
                      <td>Team policy</td>
                      <td>
                        <button
                          className="text-button danger"
                          disabled={busy}
                          onClick={() =>
                            revoke(
                              `/report-access/members/${r.technician_id}/teams/${r.team_id}`,
                            )
                          }
                        >
                          Remove membership
                        </button>
                      </td>
                    </tr>
                  ))}
                  {data.administrator_grants.map((r: Row) => (
                    <tr key={`a${r.user_id}-${r.technician_id}`}>
                      <td>{account(r.user_id)}</td>
                      <td>{technician(r.technician_id)}</td>
                      <td>
                        <Badge value={r.can_read ? "GRANTED" : "REVOKED"} />
                      </td>
                      <td>
                        {r.can_view_evidence ? "Evidence" : "No evidence"} ·{" "}
                        {r.can_export ? "Export" : "No export"}
                      </td>
                      <td>Use the explicit grant form to revise or revoke.</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
function PermissionFields() {
  return (
    <div className="form-row">
      <Field name="View frozen evidence">
        <select name="can_view_evidence" defaultValue="false">
          <option value="false">Not granted</option>
          <option value="true">Granted</option>
        </select>
      </Field>
      <Field name="Export private reports">
        <select name="can_export" defaultValue="false">
          <option value="false">Not granted</option>
          <option value="true">Granted</option>
        </select>
      </Field>
    </div>
  );
}
