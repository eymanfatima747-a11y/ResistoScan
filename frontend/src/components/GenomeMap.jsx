import { useState } from "react";
import { shortGene } from "./terms.js";

const W = 1000, PAD = 20, MID = 70;

function scaleLabel(length) {
  return length > 1e6 ? (x) => `${(x / 1e6).toFixed(1)} Mb` : (x) => `${Math.round(x / 1e3)} kb`;
}

// Each contig with genes is drawn as a line; genes on + strand above, - strand below.
function Contig({ name, length, hits, onPick }) {
  const [hover, setHover] = useState(null);
  const x = (pos) => PAD + ((W - 2 * PAD) * pos) / length;
  const fmt = scaleLabel(length);
  const levels = { 1: [], [-1]: [] };
  const placed = [...hits].sort((a, b) => a.start - b.start).map((h) => {
    const side = h.strand === "+" ? 1 : -1;
    const cx = x((h.start + h.end) / 2);
    const label = shortGene(h.gene);
    const width = label.length * 6.4 + 8;
    let level = 0;
    while (level < 3 && (levels[side][level] ?? -1e9) > cx - width / 2) level += 1;
    levels[side][level] = cx + width / 2;
    return { h, side, cx, label, y: MID - side * (24 + 17 * Math.min(level, 3)) };
  });
  return (
    <div className="contig">
      <div className="muted small">{name} · {length.toLocaleString()} bases · {hits.length} gene{hits.length === 1 ? "" : "s"}</div>
      <svg viewBox={`0 0 ${W} ${2 * MID}`} role="img" aria-label={`Genome map of ${name}`}>
        <line x1={PAD} x2={W - PAD} y1={MID} y2={MID} stroke="#c9d1da" strokeWidth="6" strokeLinecap="round" />
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <text key={t} x={x(t * length)} y={MID + 4 + 62} textAnchor="middle" className="axis">{fmt(t * length)}</text>
        ))}
        {placed.map(({ h, cx, y, label, side }) => (
          <g key={h.id} className="gene" onMouseEnter={() => setHover(h)} onMouseLeave={() => setHover(null)}
             onClick={() => onPick(h)}>
            <line x1={cx} x2={cx} y1={MID} y2={y + side * 6} stroke="#b8c2cc" strokeWidth="1" />
            <rect x={cx - (label.length * 6.4 + 8) / 2} y={y - 8} width={label.length * 6.4 + 8} height="16" rx="4"
                  className={hover?.id === h.id ? "label on" : "label"} />
            <text x={cx} y={y + 4} textAnchor="middle">{label}</text>
            <circle cx={cx} cy={MID} r="7" className="dot" />
            <circle cx={cx} cy={MID} r="16" fill="transparent" />
          </g>
        ))}
      </svg>
      <div className="map-tip">
        {hover ? <><b>{hover.gene}</b> · {hover.start.toLocaleString()}–{hover.end.toLocaleString()} ({hover.strand}) · {hover.identity} % identity · {hover.drug_class.split(";")[0]}</>
          : <span className="muted">Hover a gene for details, click it for the alignment.</span>}
      </div>
    </div>
  );
}

export default function GenomeMap({ contigs, hits, onPick }) {
  const names = Object.keys(contigs).filter((n) => hits.some((h) => h.contig === n));
  return (
    <section className="card">
      <h3>Genome map</h3>
      {!names.length && <p className="muted">No genes to show.</p>}
      {names.slice(0, 10).map((n) => (
        <Contig key={n} name={n} length={contigs[n]} hits={hits.filter((h) => h.contig === n)} onPick={onPick} />
      ))}
    </section>
  );
}
