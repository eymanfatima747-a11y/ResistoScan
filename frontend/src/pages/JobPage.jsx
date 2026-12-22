import { useEffect, useState } from "react";
import { getJSON, request } from "../api.js";
import Results from "../components/Results.jsx";

const ACTIVE = ["queued", "running"];

export default function JobPage({ id }) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let timer;
    let alive = true;
    const poll = async () => {
      try {
        const status = await getJSON(`/jobs/${id}/status`, { jobId: id });
        if (!alive) return;
        if (ACTIVE.includes(status.status)) {
          setJob(status);
          timer = setTimeout(poll, 700);
        } else {
          setJob(await getJSON(`/jobs/${id}`, { jobId: id }));
        }
      } catch (e) {
        if (alive) setError(e.message);
      }
    };
    poll();
    return () => { alive = false; clearTimeout(timer); };
  }, [id]);

  if (error) return <div className="card"><h2>Analysis #{id}</h2><div className="alert">{error}</div></div>;
  if (!job) return <div className="card">Loading…</div>;
  if (job.status === "finished") return <Results job={job} />;

  return (
    <div className="card progress-card">
      <h2>{job.file}</h2>
      <p className="muted">Analysis #{job.id} · {job.length.toLocaleString()} bases · engine: {job.engine}</p>
      <div className="progress"><div style={{ width: `${job.progress}%` }} /></div>
      <p className="step">
        {job.status === "failed" ? <span className="error">Failed: {job.error}</span>
          : job.status === "cancelled" ? "Cancelled."
          : `${job.progress} % · ${job.step}`}
      </p>
      {ACTIVE.includes(job.status) && (
        <button className="secondary" onClick={() => request(`/jobs/${id}/cancel`, { method: "POST", jobId: id })}>
          Cancel
        </button>
      )}
      {!ACTIVE.includes(job.status) && <a className="button secondary" href="#/new">Start a new analysis</a>}
    </div>
  );
}
