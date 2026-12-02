// Thin client for the HEA Discovery AI HTTP API.
const BASE = window.HEA_API_BASE || "";

async function req(path, opts = {}) {
  const r = await fetch(BASE + path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try { const j = await r.json(); msg = j.error || msg; } catch { /* not json */ }
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("application/json") ? r.json() : r.blob();
}

let metaCache = null;
export const api = {
  meta: () => (metaCache ||= req("/api/meta")),
  predict: (body) => req("/api/predict", { method: "POST", body: JSON.stringify(body) }),
  inverse: (body) => req("/api/inverse", { method: "POST", body: JSON.stringify(body) }),
  recommend: (body) => req("/api/recommend", { method: "POST", body: JSON.stringify(body) }),
  literature: (params) => req("/api/literature?" + new URLSearchParams(params)),
  stats: () => req("/api/dataset/stats"),
  metrics: () => req("/api/models/metrics"),
  oof: (key) => req(`/api/models/oof/${key}`),
  importance: () => req("/api/models/importance"),
  sources: () => req("/api/sources"),
  report: (body) => req("/api/report", { method: "POST", body: JSON.stringify(body) }),
};
