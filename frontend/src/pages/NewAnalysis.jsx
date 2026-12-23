import { useState } from "react";
import { formData, getJSON, store } from "../api.js";
import { go } from "../App.jsx";
import { TIPS } from "../components/terms.js";

const SOURCES = [
  { id: "sample", label: "Sample genome" },
  { id: "file", label: "Upload file" },
  { id: "text", label: "Paste sequence" },
  { id: "accession", label: "NCBI accession" },
];

export default function NewAnalysis({ info, user }) {
  const [source, setSource] = useState("sample");
  const [values, setValues] = useState({ sample: "mrsa", file: null, text: "", accession: "" });
  const [settings, setSettings] = useState({
    engine: info.engines.length > 1 ? "both" : "kmer", identity: 90, coverage: 80, weak: false,
  });
  const [stats, setStats] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  // Pasted DNA is sent as a file: the server limits plain text fields to 1 MB, files to 20 MB.
  const input = () => (source === "text"
    ? { file: values.text.trim() ? new File([values.text], "pasted.fasta") : null }
    : { [source]: values[source] });
  const change = (key, value) => { setValues({ ...values, [key]: value }); setStats(null); setError(""); };

  const send = async (path, extra = {}) => {
    setError("");
    try {
      return await getJSON(path, { method: "POST", body: formData({ ...input(), ...extra }) });
    } catch (e) { setError(e.message); return null; }
  };

  const check = async () => { setBusy("check"); setStats(await send("/inspect")); setBusy(""); };
  const run = async () => {
    setBusy("run");
    const job = await send("/jobs", settings);
    setBusy("");
    if (job) { store.saveKey(job.id, job.key); go("job/" + job.id); }
  };

  return (
    <div className="stack">
      <section className="hero">
        <h1>Find antibiotic resistance genes in bacterial DNA</h1>
        <p>
          Upload a bacterial genome and ResistoScan compares it with {info.genes.toLocaleString()} known
          resistance genes from CARD. It shows which genes are present, where they are, and which antibiotics
          may stop working. It also checks {info.mutations.toLocaleString()} known resistance point mutations.
        </p>
      </section>

      <section className="card">
        <h2>1. Choose your DNA</h2>
        <div className="tabs">
          {SOURCES.map((s) => (
            <button key={s.id} className={source === s.id ? "tab on" : "tab"}
                    onClick={() => { setSource(s.id); setStats(null); setError(""); }}>{s.label}</button>
          ))}
        </div>

        {source === "sample" && (
          <div className="samples">
            {Object.entries(info.samples).map(([key, label]) => (
              <label key={key} className={values.sample === key ? "sample on" : "sample"}>
                <input type="radio" name="sample" checked={values.sample === key}
                       onChange={() => change("sample", key)} />
                <b>{label.split(" (")[0]}</b>
                <span className="muted">{label.includes("(") ? label.split(" (")[1].replace(")", "") : ""}</span>
              </label>
            ))}
            <p className="hint">Sample genomes are downloaded from NCBI the first time they are used.</p>
          </div>
        )}
        {source === "file" && (
          <label className="drop">
            <input type="file" accept=".fasta,.fa,.fna,.fas,.txt"
                   onChange={(e) => change("file", e.target.files[0] || null)} />
            <b>{values.file ? values.file.name : "Choose a FASTA file"}</b>
            <span className="muted">.fasta, .fa, .fna or .txt · up to {info.max_mb} MB · many contigs allowed</span>
          </label>
        )}
        {source === "text" && (
          <textarea rows={7} spellCheck={false} placeholder={">my_contig\nATGAAAAAGTTAATTTTCTTAATTGTGATTGCTTTAGTTTTAAGTGCATGTAATTCAAAC..."}
                    value={values.text} onChange={(e) => change("text", e.target.value)} />
        )}
        {source === "accession" && (
          <div className="row">
            <input className="grow" placeholder="e.g. CP000255.1 (several separated by commas)"
                   value={values.accession} onChange={(e) => change("accession", e.target.value)} />
          </div>
        )}

        <div className="row">
          <button className="secondary" disabled={!!busy} onClick={check}>
            {busy === "check" ? "Checking…" : "Check input"}
          </button>
          {stats && (
            <span className="ok">
              ✓ {stats.records} record{stats.records > 1 ? "s" : ""} · {stats.total_length.toLocaleString()} bases · GC {stats.gc_content} %
            </span>
          )}
        </div>
      </section>

      <section className="card">
        <h2>2. Settings</h2>
        <div className="settings">
          <label>
            <span>Detection engine</span>
            <select value={settings.engine} onChange={(e) => setSettings({ ...settings, engine: e.target.value })}>
              {info.engines.length > 1 && <option value="both">Both (compare engines)</option>}
              <option value="kmer">k-mer model (ResistoScan)</option>
              {info.engines.includes("blast") && <option value="blast">BLAST+</option>}
            </select>
          </label>
          <label title={TIPS.Identity}>
            <span>Minimum identity: <b>{settings.identity} %</b></span>
            <input type="range" min="70" max="100" value={settings.identity}
                   onChange={(e) => setSettings({ ...settings, identity: Number(e.target.value) })} />
          </label>
          <label title={TIPS.Coverage}>
            <span>Minimum coverage: <b>{settings.coverage} %</b></span>
            <input type="range" min="50" max="100" value={settings.coverage}
                   onChange={(e) => setSettings({ ...settings, coverage: Number(e.target.value) })} />
          </label>
          <label className="check">
            <input type="checkbox" checked={settings.weak}
                   onChange={(e) => setSettings({ ...settings, weak: e.target.checked })} />
            <span>Also show weak hits (below the thresholds)</span>
          </label>
        </div>
      </section>

      {error && <div className="alert">{error}</div>}
      <div className="row end">
        {!user && <span className="muted">Not logged in: your result is kept for 24 hours. <a href="#/login">Log in</a> to save history.</span>}
        <button className="primary big" disabled={!!busy} onClick={run}>
          {busy === "run" ? "Starting…" : "Run analysis"}
        </button>
      </div>
    </div>
  );
}
