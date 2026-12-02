// Small DOM + formatting helpers shared by all pages.

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export const $ = (sel, root = document) => root.querySelector(sel);

export function fmt(v, d = 0) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  return Number(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
}
export const pct = (v, d = 0) => (v === null || v === undefined ? "–" : `${fmt(v * 100, d)}%`);

export function formulaNode(comp) {
  // comp: {El: at.%}
  const span = h("span", { class: "formula" });
  Object.entries(comp).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).forEach(([el, v]) => {
    span.append(el, h("sub", {}, fmt(v, v % 1 ? 1 : 0)));
  });
  return span;
}

export function formulaText(comp) {
  return Object.entries(comp).sort((a, b) => b[1] - a[1]).map(([e, v]) => `${e}${fmt(v, v % 1 ? 1 : 0)}`).join("");
}

export function domainBadge(status) {
  const cls = status === "in-domain" ? "ok" : status === "borderline" || status === "partly out-of-domain" ? "warn" : "bad";
  const label = { "in-domain": "Within data domain", borderline: "Edge of data domain", "partly out-of-domain": "Partly outside data domain", "out-of-domain": "Outside data domain" }[status] || status;
  return h("span", { class: `badge ${cls}`, title: "Applicability domain of the models" }, label);
}

export function trustBadge(t) {
  const cls = t.level === "high" ? "ok" : t.level === "moderate" ? "neutral" : t.level === "moderate-low" ? "warn" : "bad";
  const label = { high: "Higher confidence", moderate: "Moderate confidence", "moderate-low": "Use with caution", low: "Treat as speculative" }[t.level];
  return h("span", { class: `badge ${cls}`, title: t.message }, label);
}

export function evidence(kind) {
  const map = { experimental: ["measured", "Published measurement"], measured: ["measured", "Published measurement"], prediction: ["predicted", "ML prediction"], hypothetical: ["hypothetical", "Hypothetical alloy"] };
  const [cls, label] = map[kind] || map.prediction;
  return h("span", { class: `ev ev-${cls}` }, h("i"), label);
}

export function loading(text = "Working…") { return h("div", { class: "loading", role: "status" }, text); }
export function errorBox(e) { return h("div", { class: "callout bad", role: "alert" }, String(e.message || e)); }
export function empty(text, action) { return h("div", { class: "empty" }, h("p", { style: { margin: "0 auto 8px" } }, text), action || ""); }

export function toast(msg) {
  const t = h("div", { class: "toast", role: "status" }, msg);
  document.body.append(t);
  setTimeout(() => t.remove(), 2600);
}

export function pageHead(title, desc, right) {
  return h("header", { class: "page-head" }, h("div", {}, h("h1", {}, title), desc ? h("p", {}, desc) : ""), right || "");
}

export function panel(title, desc, ...body) {
  return h("section", { class: "panel" }, title ? h("div", { class: "panel-head" }, h("div", {}, h("h2", {}, title), desc ? h("p", {}, desc) : "")) : "", ...body);
}

export function table(cols, rows, opts = {}) {
  const thead = h("thead", {}, h("tr", {}, cols.map((c) => h("th", { class: c.num ? "num" : "" }, c.label))));
  const tbody = h("tbody", {}, rows.map((r, i) => h("tr", { class: opts.rowClass ? opts.rowClass(r, i) : "" },
    cols.map((c) => h("td", { class: c.num ? "num" : "" }, c.render ? c.render(r, i) : r[c.key])))));
  return h("div", { class: "table-wrap" }, h("table", {}, thead, tbody));
}

export function download(name, content, type = "application/json") {
  const blob = content instanceof Blob ? content : new Blob([content], { type });
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export function tabs(items, onSelect) {
  const bar = h("div", { class: "tabs", role: "tablist" });
  items.forEach((it, i) => {
    const b = h("button", { role: "tab", "aria-selected": i === 0 ? "true" : "false", onClick: () => {
      bar.querySelectorAll("button").forEach((x) => x.setAttribute("aria-selected", "false"));
      b.setAttribute("aria-selected", "true");
      onSelect(it.key);
    } }, it.label);
    bar.append(b);
  });
  return bar;
}

export const store = {
  get(k, d) { try { const v = localStorage.getItem("hea:" + k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("hea:" + k, JSON.stringify(v)); } catch { /* storage unavailable */ } },
};

export const PROP_ORDER = ["hardness", "ys_T", "uts_T", "elongation_T", "ys_C"];
export const ELEMENT_COLORS = ["#2f5e9e", "#a5612f", "#6a3f96", "#c8a13a", "#3f7f74", "#9a3b4f", "#5a6b2f", "#7a7f88", "#1f4e79", "#b07a5a"];

// Link a reference: real DOIs go to doi.org; citation keys (no DOI in the source) are shown as plain text.
export function refLink(ref, label) {
  if (ref && /^10\.\d{4,9}\//.test(ref)) return h("a", { href: `https://doi.org/${ref}`, target: "_blank", rel: "noopener" }, label || ref);
  return h("span", { title: "The source dataset cites this paper by a key, not a DOI" }, `ref. key ${ref} (no DOI)`);
}
