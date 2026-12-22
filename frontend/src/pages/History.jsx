import { useEffect, useState } from "react";
import { getJSON, request } from "../api.js";

export default function History({ user }) {
  const [rows, setRows] = useState([]);
  const [pick, setPick] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [error, setError] = useState("");

  const load = () => getJSON("/jobs").then(setRows).catch((e) => setError(e.message));
  useEffect(() => { if (user) load(); }, [user]);

  if (!user) {
    return (
      <div className="card">
        <h2>History</h2>
        <p>Log in to keep a history of your analyses, reopen them later and compare two genomes.</p>
        <a className="button primary" href="#/login">Log in or register</a>
      </div>
    );
  }

  const toggle = (id) => setPick(pick.includes(id) ? pick.filter((x) => x !== id) : [...pick, id].slice(-2));
  const remove = (id) => request(`/jobs/${id}`, { method: "DELETE" }).then(load).catch((e) => setError(e.message));
  const compare = () => getJSON(`/compare?a=${pick[0]}&b=${pick[1]}`).then(setComparison).catch((e) => setError(e.message));

  return (
    <div className="stack">
      <section className="card">
        <div className="row between">
          <h2>Your analyses</h2>
          <button className="primary" disabled={pick.length !== 2} onClick={compare}>Compare 2 selected</button>
        </div>
        {error && <div className="alert">{error}</div>}
        <div className="scroll">
          <table>
            <thead><tr><th></th><th>#</th><th>Date</th><th>File</th><th>Size</th><th>Engine</th><th>Status</th><th>Genes</th><th></th></tr></thead>
            <tbody>
              {rows.map((j) => (
                <tr key={j.id}>
                  <td><input type="checkbox" checked={pick.includes(j.id)} disabled={j.status !== "finished"} onChange={() => toggle(j.id)} /></td>
                  <td>{j.id}</td>
                  <td className="small">{j.date}</td>
                  <td><a href={`#/job/${j.id}`}>{j.file}</a></td>
                  <td className="small">{(j.length / 1e6).toFixed(2)} Mb</td>
                  <td>{j.engine}</td>
                  <td><span className={"badge " + j.status}>{j.status}</span></td>
                  <td>{j.genes}</td>
                  <td><button className="ghost small" onClick={() => remove(j.id)}>Delete</button></td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={9} className="muted">No analyses yet. <a href="#/new">Start one</a>.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {comparison && (
        <section className="card">
          <h3>#{comparison.a.id} {comparison.a.file} vs #{comparison.b.id} {comparison.b.file}</h3>
          <p className="muted">{comparison.shared} shared genes out of {comparison.rows.length}.</p>
          <div className="scroll">
            <table>
              <thead><tr><th>Gene</th><th>Drug class</th><th>#{comparison.a.id}</th><th>#{comparison.b.id}</th></tr></thead>
              <tbody>
                {comparison.rows.map((r) => (
                  <tr key={r.gene}>
                    <td><b>{r.gene}</b></td><td className="small">{r.drug_class.split(";").join(", ")}</td>
                    <td>{r.a ? "✓" : "–"}</td><td>{r.b ? "✓" : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
