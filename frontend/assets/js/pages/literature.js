import { api } from "../api.js";
import { h, refLink, fmt, pageHead, panel, loading, errorBox, empty, evidence } from "../ui.js";
import { periodicTable } from "../ptable.js";

const PROPS = [["", "Any property"], ["hardness", "Hardness"], ["ys_T", "Yield strength (tension)"], ["ys_C", "Yield strength (compression)"], ["uts_T", "UTS"], ["elongation_T", "Elongation"], ["max_strength_C", "Max. compressive strength"], ["phase", "Phase / microstructure"]];
const PNAME = { hardness: "Hardness", ys: "Yield strength", uts: "UTS", elongation: "Elongation", max_strength: "Max. compressive strength", comp_strain: "Compressive strain" };

export async function render(main, params) {
  const meta = await api.meta();
  const st = { elements: new Set((params.get("elements") || "").split(",").filter(Boolean)), mode: params.get("mode") || "contains", q: params.get("q") || "", prop: params.get("prop") || "", near: params.get("near") || "" };
  const out = h("div");
  const pt = periodicTable({ elements: meta.elements, selected: st.elements, compact: true, label: "Filter by elements", onToggle: (s) => { st.elements.has(s) ? st.elements.delete(s) : st.elements.add(s); pt.redraw(st.elements); } });
  const q = h("input", { type: "search", value: st.q, placeholder: "Title words, DOI or formula", style: { width: "100%" } });
  const near = h("input", { type: "text", value: st.near, placeholder: "e.g. CoCrFeMnNi", style: { width: "100%" } });
  const prop = h("select", {}, PROPS.map(([k, l]) => h("option", { value: k, selected: k === st.prop || null }, l)));
  const mode = h("select", {}, h("option", { value: "contains", selected: st.mode === "contains" || null }, "contain all selected elements"), h("option", { value: "exact", selected: st.mode === "exact" || null }, "consist of exactly these elements"));
  const btn = h("button", { class: "btn-primary", onClick: run }, "Search papers");
  [q, near].forEach((i) => i.addEventListener("keydown", (e) => e.key === "Enter" && run()));
  main.append(pageHead("Literature explorer", "Every number here is a published measurement traced to its paper. Titles are shown when the source dataset provides them; otherwise the DOI is the reference."),
    h("div", { class: "split" }, h("div", { class: "stack" },
      panel("Alloy system", null, pt, h("label", { style: { marginTop: "8px" } }, "Alloys that", mode)),
      panel("Filters", null, h("div", { class: "stack" }, h("label", {}, "Text", q), h("label", {}, "Compositions close to (within 10 at.%)", near), h("label", {}, "Property", prop), h("div", { class: "row" }, btn, h("button", { class: "btn-ghost", onClick: () => { st.elements.clear(); pt.redraw(st.elements); q.value = near.value = ""; prop.value = ""; run(); } }, "Reset"))))), out));
  async function run() {
    out.replaceChildren(loading("Searching…"));
    const p = { q: q.value, prop: prop.value, mode: mode.value, limit: 40 };
    if (st.elements.size) p.elements = [...st.elements].join(",");
    if (near.value.trim()) p.near = near.value.trim();
    history.replaceState(null, "", "#/literature?" + new URLSearchParams(Object.entries(p).filter(([, v]) => v)));
    try {
      const r = await api.literature(p);
      if (r.error) { out.replaceChildren(errorBox(r.error)); return; }
      out.replaceChildren(r.papers.length ? panel(`${fmt(r.n_papers)} papers · ${fmt(r.n_records)} records`, r.note || (r.n_papers > r.papers.length ? `Showing the ${r.papers.length} most recent.` : ""),
        h("div", {}, r.papers.map(paper))) : empty("No published records match. Remove a filter or widen the element selection."));
    } catch (e) { out.replaceChildren(errorBox(e)); }
  }
  run();
}

function paper(p) {
  const meas = p.measurements;
  const rows = meas.slice(0, 12).map((m) => h("tr", {}, h("td", {}, m.formula), h("td", {}, `${PNAME[m.property] || m.property}${m.test_mode ? (m.test_mode === "T" ? " (tension)" : " (compression)") : ""}`),
    h("td", { class: "num" }, `${fmt(m.value)} ${m.unit}`), h("td", { class: "num" }, m.temp_C == null ? "–" : `${fmt(m.temp_C)} °C`), h("td", { class: "small" }, m.processing || "–"),
    m.distance_atpct != null ? h("td", { class: "num small" }, `${fmt(m.distance_atpct, 1)} at.%`) : ""));
  return h("article", { class: "paper" },
    h("h3", {}, p.title || "Title not provided by the source dataset"),
    h("div", { class: "row small muted" }, p.year ? String(p.year) : "", p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener" }, `doi:${p.doi}`) : refLink(p.doi), `${p.n_alloys} alloys, ${p.n_records} records`, evidence("experimental"), `via ${p.sources.join(", ")}`),
    rows.length ? h("div", { class: "table-wrap", style: { marginTop: "6px" } }, h("table", {}, h("tbody", {}, rows))) : "",
    meas.length > 12 ? h("div", { class: "small muted" }, `+ ${meas.length - 12} more measurements`) : "",
    p.phases.length ? h("div", { class: "small", style: { marginTop: "6px" } }, "Reported microstructures: ", [...new Set(p.phases.map((x) => `${x.formula}: ${x.microstructure}`))].slice(0, 6).join("; ")) : "");
}
