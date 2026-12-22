import { useEffect, useState } from "react";
import { formData, getJSON, request } from "../api.js";

export default function Admin({ user }) {
  const [data, setData] = useState(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  const load = () => getJSON("/admin/overview").then(setData).catch((e) => setError(e.message));
  useEffect(() => { if (user?.role === "admin") load(); }, [user]);

  if (user?.role !== "admin") return <div className="card"><h2>Admin</h2><p>Only administrators can open this page.</p></div>;

  const disable = (id) => request(`/admin/users/${id}/disable`, { method: "POST" }).then(load).catch((e) => setError(e.message));
  const upload = async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    setNote("Building a new model from this CARD archive… this takes about a minute.");
    try {
      const reply = await getJSON("/admin/model", { method: "POST", body: formData({ file }) });
      setNote(`Model rebuilt with CARD ${reply.card_version}.`);
      load();
    } catch (e) { setNote(""); setError(e.message); }
  };

  return (
    <div className="stack">
      {error && <div className="alert">{error}</div>}
      {data && (
        <>
          <section className="card">
            <h2>Detection model</h2>
            <div className="tiles">
              <div className="tile"><b>{data.model.card_version}</b><span>CARD version</span></div>
              <div className="tile"><b>{data.model.genes.toLocaleString()}</b><span>reference genes</span></div>
              <div className="tile"><b>{(data.model.kmers / 1e6).toFixed(1)} M</b><span>indexed {data.model.k}-mers</span></div>
              <div className="tile"><b>{data.model.mutations.toLocaleString()}</b><span>known point mutations</span></div>
            </div>
            <p className="muted small">Built {data.model.model_built} · engines: {data.model.engines.join(", ")}</p>
            <label className="drop small-drop">
              <input type="file" accept=".bz2" onChange={upload} />
              <b>Update CARD</b><span className="muted">Upload a newer card-data.tar.bz2 from card.mcmaster.ca to rebuild and save the model.</span>
            </label>
            {note && <p>{note}</p>}
          </section>

          <section className="card">
            <h3>Users</h3>
            <table>
              <thead><tr><th>Email</th><th>Role</th><th>Status</th><th>Joined</th><th></th></tr></thead>
              <tbody>
                {data.users.map((u) => (
                  <tr key={u.id}>
                    <td>{u.email}</td><td>{u.role}</td><td>{u.active ? "active" : "disabled"}</td>
                    <td className="small">{u.created_at}</td>
                    <td>{u.active && u.id !== user.id && <button className="ghost small" onClick={() => disable(u.id)}>Disable</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="card">
            <h3>All analyses</h3>
            <div className="scroll">
              <table>
                <thead><tr><th>#</th><th>Date</th><th>Owner</th><th>File</th><th>Engine</th><th>Status</th><th>Genes</th></tr></thead>
                <tbody>
                  {data.jobs.map((j) => (
                    <tr key={j.id}>
                      <td><a href={`#/job/${j.id}`}>{j.id}</a></td><td className="small">{j.date}</td><td>{j.owner}</td>
                      <td>{j.file}</td><td>{j.engine}</td><td><span className={"badge " + j.status}>{j.status}</span></td><td>{j.genes}</td>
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
