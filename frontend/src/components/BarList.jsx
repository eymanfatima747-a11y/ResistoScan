import { useState } from "react";
import { cleanClass } from "./terms.js";

// Horizontal bar list: one bar per class, length = number of genes.
export default function BarList({ title, rows, limit = 12 }) {
  const [all, setAll] = useState(false);
  const top = Math.max(1, ...rows.map((r) => r.count));
  const visible = all ? rows : rows.slice(0, limit);
  return (
    <section className="card">
      <h3>{title}</h3>
      {!rows.length && <p className="muted">Nothing detected.</p>}
      <div className="bars">
        {visible.map((r) => (
          <div className="bar-row" key={r.name}>
            <span className="bar-label" title={r.name}>{cleanClass(r.name)}</span>
            <span className="bar-track">
              <span className="bar" style={{ width: `${(100 * r.count) / top}%` }} />
              <span className="bar-tip">{r.genes.join(", ")}</span>
            </span>
            <span className="bar-value">{r.count}</span>
          </div>
        ))}
      </div>
      {rows.length > limit && (
        <button className="link" onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${rows.length}`}
        </button>
      )}
    </section>
  );
}
