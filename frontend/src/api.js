// Small wrapper around fetch for the ResistoScan API.
const BASE = import.meta.env.VITE_API_BASE || "";

export const store = {
  get token() { return localStorage.getItem("rs_token") || ""; },
  set token(value) { value ? localStorage.setItem("rs_token", value) : localStorage.removeItem("rs_token"); },
  keyFor(id) { return JSON.parse(localStorage.getItem("rs_keys") || "{}")[id] || ""; },
  saveKey(id, key) {
    if (!key) return;
    const keys = JSON.parse(localStorage.getItem("rs_keys") || "{}");
    keys[id] = key;
    localStorage.setItem("rs_keys", JSON.stringify(keys));
  },
  guestJobs() { return Object.keys(JSON.parse(localStorage.getItem("rs_keys") || "{}")).map(Number); },
};

export async function request(path, { method = "GET", body, json, jobId } = {}) {
  const headers = {};
  if (store.token) headers.Authorization = `Bearer ${store.token}`;
  if (jobId && store.keyFor(jobId)) headers["X-Job-Key"] = store.keyFor(jobId);
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }
  const reply = await fetch(BASE + "/api" + path, { method, headers, body }).catch(() => {
    throw new Error("Cannot reach the ResistoScan server. Check that the backend is running, then try again.");
  });
  if (!reply.ok) {
    const data = await reply.json().catch(() => ({}));
    const detail = typeof data.detail === "string" ? data.detail
      : Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ")
      : `Request failed (${reply.status})`;
    const error = new Error(detail);
    error.status = reply.status;
    throw error;
  }
  return reply;
}

export const getJSON = (path, options) => request(path, options).then((r) => r.json());

export function formData(values) {
  const data = new FormData();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== "") data.append(key, value);
  });
  return data;
}

export async function download(path, jobId, fileName) {
  const blob = await (await request(path, { jobId })).blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
