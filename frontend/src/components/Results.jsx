import { useMemo, useState } from "react";
import { download, getJSON } from "../api.js";
import BarList from "./BarList.jsx";
import GenomeMap from "./GenomeMap.jsx";
import { TIPS, cleanClass } from "./terms.js";

const COLUMNS = ["Gene", "Category", "Identity", "Coverage", "Contig", "Position", "Strand", "Drug class", "Mechanism"];

export default function Results({ job }) {
  const engines = [...new Set(job.hits.map((h) => h.engine))];
  const [engine, setEngine] = useState(engines.includes("kmer") ? "kmer" : engines[0]);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");

  const hits = useMemo(() => job.hits.filter((h) => h.engine === engine), [job, engine]);
  const strong = hits.filter((h) => h.category !== "Weak");
  const shown = hits.filter((h) =>
    (h.gene + h.drug_class + h.mechanism + h.family).toLowerCase().includes(filter.toLowerCase()));

  const open = async (hit) => {
    setSelected({ ...hit, loading: true });
    try {
      const detail = await getJSON(`/jobs/${job.id}/hits/${hit.id}`, { jobId: job.id });
      setSelected({ ...hit, ...detail });
    } catch (e) { setError(e.message); }
  };
  const save = (kind) => download(`/jobs/${job.id}/report.${kind}`, job.id, `resistoscan_${job.id}.${kind}`)
    .catch((e) => setError(e.message));

  return (
    <div className="stack">
      <section className="card">
        <div className="row between">
          <div>
            <h1 className="title">{job.file}</h1>
            <p className="muted">
              Analysis #{job.id} · finished {job.finished_at} · CARD {job.card_version} ·
              identity ≥ {job.identity_min} %, coverage ≥ {job.coverage_min} %
            </p>
          </div>
          <div className="row">
            <button className="secondary" onClick={() => save("csv")}>Download CSV</button>
            <button className="primary" onClick={() => save("pdf")}>Download PDF report</button>
          </div>
        </div>
        {error && <div className="alert">{error}</div>}

        <div className="tiles">
          <div className="tile"><b>{new Set(strong.map((h) => h.gene)).size}</b><span>resistance genes</span></div>
          <div className="tile"><b>{job.classes.length}</b><span>antibiotic classes affected</span></div>
          <div className="tile"><b>{job.mutations.length}</b><span>resistance point mutations</span></div>
          <div className="tile"><b>{(job.length / 1e6).toFixed(2)} Mb</b><span>{Object.keys(job.contigs).length} contig(s) · GC {job.gc} %</span></div>
        </div>

        <h3>Likely resistant to</h3>
        <div className="chips">
          {job.classes.length ? job.classes.map((c) => (
            <span key={c.name} className="chip" title={c.genes.join(", ")}>{cleanClass(c.name)}</span>
          )) : <span className="muted">No acquired resistance genes detected.</span>}
        </div>

        <p className="muted small">
          This list also counts natural chromosomal genes, such as efflux pumps, that many bacteria carry. Look at
          the mechanism and the gene names before deciding a strain is dangerous.
        </p>
        <p className="muted small">
          Run time: {Object.entries(job.run_times).map(([k, v]) => `${k} ${v} s`).join(" · ")}
          {job.agreement != null && ` · engines agree on ${job.agreement} % of genes`}
        </p>
      </section>

      {job.mutations.length > 0 && (
        <section className="card">
          <h3>Resistance point mutations</h3>
          <p className="muted small">Single amino-acid changes in the bacterium's own genes that CARD links to resistance.</p>
          <table>
            <thead><tr><th>Gene</th><th>Change</th><th>Contig</th><th>Drug class</th></tr></thead>
            <tbody>
              {job.mutations.map((m) => (
                <tr key={m.contig + m.position + m.mutation}>
                  <td><b>{m.gene}</b></td><td><code>{m.mutation}</code></td><td>{m.contig}</td><td>{m.drug_class}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <div className="grid2">
        <BarList title="Genes by drug class" rows={job.classes} />
        <BarList title="Genes by resistance mechanism" rows={job.mechanisms} />
      </div>

      <GenomeMap contigs={job.contigs} hits={strong} onPick={open} />

      <section className="card">
        <div className="row between">
          <h3>Detected genes</h3>
          <div className="row">
            {engines.length > 1 && (
              <div className="segmented">
                {engines.map((e) => (
                  <button key={e} className={e === engine ? "on" : ""} onClick={() => setEngine(e)}>
                    {e === "kmer" ? "k-mer model" : "BLAST+"}
                  </button>
                ))}
              </div>
            )}
            <input placeholder="Filter by gene, drug or mechanism" value={filter} onChange={(e) => setFilter(e.target.value)} />
          </div>
        </div>
        <p className="muted small">Click a row to see the alignment against the CARD reference.</p>
        <div className="scroll">
          <table className="hits">
            <thead><tr>{COLUMNS.map((c) => <th key={c} title={TIPS[c]}>{c}</th>)}</tr></thead>
            <tbody>
              {shown.map((h) => (
                <tr key={h.id} className={selected?.id === h.id ? "pick on" : "pick"} onClick={() => open(h)}>
                  <td><b>{h.gene}</b><div className="muted small">{h.aro}</div></td>
                  <td><span className={"badge " + h.category.toLowerCase()}>{h.category}</span></td>
                  <td>{h.identity.toFixed(1)} %</td>
                  <td>{h.coverage.toFixed(1)} %</td>
                  <td className="small">{h.contig}</td>
                  <td className="small">{h.start.toLocaleString()}–{h.end.toLocaleString()}</td>
                  <td>{h.strand}</td>
                  <td className="small">{h.drug_class.split(";").map(cleanClass).join(", ")}</td>
                  <td className="small">{h.mechanism}</td>
                </tr>
              ))}
              {!shown.length && <tr><td colSpan={COLUMNS.length} className="muted">No genes match.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {selected && (
        <section className="card">
          <div className="row between">
            <h3>{selected.gene} <span className="muted">({selected.aro})</span></h3>
            <button className="ghost" onClick={() => setSelected(null)}>Close</button>
          </div>
          <dl className="facts">
            <dt>Gene family</dt><dd>{selected.family}</dd>
            <dt>Drug class</dt><dd>{selected.drug_class.split(";").join(", ")}</dd>
            <dt>Mechanism</dt><dd>{selected.mechanism}</dd>
            <dt>Location</dt><dd>{selected.contig}: {selected.start.toLocaleString()}–{selected.end.toLocaleString()} ({selected.strand} strand)</dd>
            <dt>Match</dt><dd>{selected.identity} % identity over {selected.coverage} % of the gene
              {selected.mismatches != null && ` · ${selected.mismatches} mismatches · ${selected.gaps} gap positions`}</dd>
          </dl>
          {selected.loading ? <p>Loading alignment…</p> : <pre className="alignment">{selected.alignment}</pre>}
        </section>
      )}
    </div>
  );
}
