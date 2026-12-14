import {text} from '../locale';
import { useEffect, useState, type FormEvent } from "react";
import { api, send, type Row } from "../api";
import { TableScroll, Field, ErrorMessage, Badge } from "../components";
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
      setNotice("Açık raporlama kapsamı kaydedildi ve denetim geçmişine işlendi.");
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
        "Raporlama kapsamı kaldırıldı. Mevcut anlık görüntüler için güncel ve geçerli erişim izni gerekir.",
      );
      setRevision((v) => v + 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const account = (id: number) =>
    data?.accounts.find((a: Row) => a.id === id)?.name || `Kullanıcı #${id}`;
  const technician = (id: number) =>
    data?.technicians.find((a: Row) => a.id === id)?.name ||
    `Teknisyen #${id}`;
  const team = (id: number) =>
    data?.teams.find((a: Row) => a.id === id)?.name || `Ekip #${id}`;
  return (
    <div className="analytics-workspace">
      <section className="privacy-strip">
        <ShieldCheck size={20} />
        <div>
          <strong>Açık rapor izinleri</strong>
          <p>
            Erişim yönetimi, özel raporları görme yetkisi sağlamaz. Sistem yöneticileri için teknisyene özel izin, servis yöneticileri için ekip üyeliği gerekir.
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
          Rapor erişim ayarları yükleniyor…
        </div>
      )}
      {!data && error && (
        <section className="panel empty">
          <h2>Erişim izni gerekli</h2>
          <p>
            Bu ayarları yönetmek için açık MANAGE_REPORT_ACCESS izni gerekir.
          </p>
        </section>
      )}
      {data && (
        <>
          <div className="access-form-grid">
            <section className="panel">
              <div className="panel-heading">
                <h2>Servis ekibi oluştur</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "teams")}
              >
                <Field name="Ekip adı">
                  <input name="name" required minLength={3} maxLength={120} />
                </Field>
                <button className="primary" disabled={busy}>
                  <Plus size={15} />
                  Ekip oluştur
                </button>
              </form>
            </section>
            <section className="panel">
              <div className="panel-heading">
                <h2>Teknisyeni ekibe ata</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "members")}
              >
                <Field name="Ekip teknisyeni">
                  <select name="technician_id" required>
                    {data.technicians.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field name="Teknisyenin ekibi">
                  <select name="team_id" required>
                    {data.teams.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {text(t.name)}
                      </option>
                    ))}
                  </select>
                </Field>
                <button className="primary" disabled={busy}>
                  Teknisyeni ata
                </button>
              </form>
            </section>
          </div>
          <div className="access-form-grid">
            <section className="panel">
              <div className="panel-heading">
                <h2>Servis yöneticisinin ekip kapsamı</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "managers")}
              >
                <Field name="Servis yöneticisi">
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
                <Field name="Yöneticinin ekibi">
                  <select name="team_id" required>
                    {data.teams.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {text(t.name)}
                      </option>
                    ))}
                  </select>
                </Field>
                <PermissionFields />
                <button className="primary" disabled={busy}>
                  Yönetici kapsamını kaydet
                </button>
              </form>
            </section>
            <section className="panel">
              <div className="panel-heading">
                <h2>Sistem yöneticisine teknisyen bazlı açık izin</h2>
              </div>
              <form
                className="configuration-body form-stack"
                onSubmit={(e) => submit(e, "administrator-grants")}
              >
                <Field name="Sistem yöneticisi">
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
                <Field name="Raporlanan teknisyen">
                  <select name="technician_id" required>
                    {data.technicians.map((t: Row) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field name="Özel raporları oku">
                  <select name="can_read" defaultValue="false">
                    <option value="false">İzin verilmedi / kaldır</option>
                    <option value="true">Açık izin verildi</option>
                  </select>
                </Field>
                <PermissionFields />
                <Field name="İzin gerekçesi">
                  <textarea
                    name="reason"
                    required
                    minLength={10}
                    maxLength={1000}
                  />
                </Field>
                <button className="primary" disabled={busy}>
                  Açık izni kaydet
                </button>
              </form>
            </section>
          </div>
          <section className="panel">
            <div className="panel-heading">
              <h2>Güncel raporlama kapsamı</h2>
            </div>
            <TableScroll label="Erişim kapsamı">
              <table>
                <thead>
                  <tr>
                    <th>HESAP / TEKNİSYEN</th>
                    <th>EKİP / TEKNİSYEN</th>
                    <th>RAPOR OKUMA</th>
                    <th>KANIT / DIŞA AKTARMA</th>
                    <th>İŞLEM</th>
                  </tr>
                </thead>
                <tbody>
                  {data.managers.map((r: Row) => (
                    <tr key={`m${r.manager_id}-${r.team_id}`}>
                      <td>{account(r.manager_id)}</td>
                      <td>{text(team(r.team_id))}</td>
                      <td>
                        <Badge value="GRANTED" />
                      </td>
                      <td>
                        {r.can_view_evidence ? "Kanıt" : "Kanıt izni yok"} ·{" "}
                        {r.can_export ? "Dışa aktarma" : "Dışa aktarma izni yok"}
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
                          Yönetici kapsamını kaldır
                        </button>
                      </td>
                    </tr>
                  ))}
                  {data.members.map((r: Row) => (
                    <tr key={`t${r.technician_id}-${r.team_id}`}>
                      <td>{technician(r.technician_id)}</td>
                      <td>{text(team(r.team_id))}</td>
                      <td>Teknisyen üyeliği</td>
                      <td>Ekip politikası</td>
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
                          Üyeliği kaldır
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
                        {r.can_view_evidence ? "Kanıt" : "Kanıt izni yok"} ·{" "}
                        {r.can_export ? "Dışa aktarma" : "Dışa aktarma izni yok"}
                      </td>
                      <td>Değiştirmek veya kaldırmak için açık izin formunu kullanın.</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          </section>
        </>
      )}
    </div>
  );
}
function PermissionFields() {
  return (
    <div className="form-row">
      <Field name="Dondurulmuş kanıtları görüntüle">
        <select name="can_view_evidence" defaultValue="false">
          <option value="false">İzin verilmedi</option>
          <option value="true">İzin verildi</option>
        </select>
      </Field>
      <Field name="Özel raporları dışa aktar">
        <select name="can_export" defaultValue="false">
          <option value="false">İzin verilmedi</option>
          <option value="true">İzin verildi</option>
        </select>
      </Field>
    </div>
  );
}
