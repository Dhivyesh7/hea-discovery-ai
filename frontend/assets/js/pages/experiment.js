import { api } from "../api.js";
import { h, refLink, fmt, pct, pageHead, panel, loading, errorBox, empty, store, formulaNode, evidence, download } from "../ui.js";
import { periodicTable } from "../ptable.js";

const OBJ = [["hardness", "Vickers hardness"], ["ys_T", "Yield strength (tension)"], ["uts_T", "Ultimate tensile strength"], ["elongation_T", "Tensile elongation"], ["ys_C", "Yield strength (compression)"]];

export async function render(main) {
  const meta = await api.meta();
  const st = store.get("experiment", { elements: ["Al", "Co", "Cr", "Fe", "Ni", "Ti", "Cu"], objective: "hardness", secondary: "", kappa: 1.5, processing: "as_cast", n: 6 });
  if (!meta.processing_presets[st.processing]) st.processing = "as_cast";
  const out = h("div", {}, empty("Choose the elements your lab can use and the property to improve, then ask for recommendations."));
  const pt = periodicTable({ elements: meta.elements, selected: new Set(st.elements), compact: true, training: new Set(meta.training_elements), label: "Elements to explore",
    onToggle: (s) => { st.elements = st.elements.includes(s) ? st.elements.filter((e) => e !== s) : [...st.elements, s].slice(0, 12); pt.redraw(new Set(st.elements)); save(); } });
  const sel = (opts, v, f, extra) => { const s = h("select", {}, extra || "", opts.map(([k, l]) => h("option", { value: k, selected: k === v || null }, l))); s.addEventListener("change", () => { f(s.value); save(); }); return s; };
  const kappa = h("input", { type: "range", min: 0, max: 3, step: 0.25, value: st.kappa, "aria-label": "Exploration weight" });
  const kLabel = h("span", { class: "small" });
  const setK = () => { st.kappa = +kappa.value; kLabel.textContent = st.kappa < 0.75 ? "Mostly exploit: best predicted performers" : st.kappa < 2 ? "Balanced: good performers where the model is unsure" : "Mostly explore: fill the largest data gaps"; save(); };
  kappa.addEventListener("input", setK); setK();
  const btn = h("button", { class: "btn-primary", onClick: run }, "Recommend experiments");
  function save() { store.set("experiment", st); }
  main.append(pageHead("Next experiment", "Which alloy should the lab make next? The assistant balances predicted performance against model uncertainty, so each experiment either finds a better alloy or teaches the model the most."),
    h("div", { class: "split" }, h("div", { class: "stack" },
      panel("Search space", "Elements the furnace can use.", pt),
      panel("Goal", null, h("div", { class: "stack" },
        h("div", { class: "field-row" }, h("label", {}, "Property to improve", sel(OBJ, st.objective, (v) => (st.objective = v))), h("label", {}, "Also consider", sel(OBJ, st.secondary, (v) => (st.secondary = v), h("option", { value: "" }, "nothing else")))),
        h("label", {}, "Exploration weight", kappa, kLabel),
        h("label", {}, "Processing route", sel(Object.entries(meta.processing_presets).map(([k, v]) => [k, v.label]), st.processing, (v) => (st.processing = v))),
        h("div", { class: "row" }, btn)))), out));
  async function run() {
    if (st.elements.length < 3) { out.replaceChildren(errorBox("Choose at least three elements.")); return; }
    btn.disabled = true; out.replaceChildren(loading("Scoring candidate experiments…"));
    try { out.replaceChildren(view(await api.recommend({ elements: st.elements, objective: st.objective, secondary: st.secondary || null, kappa: st.kappa, processing: st.processing, n: st.n }))); }
    catch (e) { out.replaceChildren(errorBox(e)); }
    btn.disabled = false;
  }
}

function view(res) {
  return h("div", { class: "stack" },
    panel("Suggested experiments", `${res.pool_size} candidate compositions scored. ${res.method}.`,
      h("div", { class: "stack" }, res.recommendations.map((r) => h("article", { class: "cand" },
        h("div", { class: "row" }, h("b", { style: { fontFamily: "var(--serif)" } }, `#${r.rank}`), formulaNode(r.composition), h("span", { class: "spacer" }), evidence("hypothetical"),
          h("span", { class: `badge ${r.literature.representation === "well represented" ? "neutral" : r.literature.representation === "sparsely represented" ? "warn" : "bad"}` }, `Literature: ${r.literature.representation}`)),
        h("div", { class: "grid grid-2", style: { marginTop: "10px" } },
          h("div", {}, h("b", { class: "small" }, "Why it is worth making"), h("ul", { class: "small", style: { margin: "4px 0", paddingLeft: "18px" } }, r.why.map((w) => h("li", {}, w))),
            h("b", { class: "small" }, "What the experiment would tell us"), h("p", { class: "small" }, r.information_gain)),
          h("div", {},
            h("table", {}, h("tbody", {}, Object.values(r.predictions).map((p) => h("tr", {}, h("td", {}, p.label), h("td", { class: "num" }, h("b", {}, fmt(p.value)), ` ${p.unit}`), h("td", { class: "num small muted" }, `90%: ${fmt(p.interval90[0])}–${fmt(p.interval90[1])}`))))),
            h("div", { class: "small", style: { marginTop: "8px" } }, "Score: exploitation ", h("b", {}, fmt(r.acquisition.utility, 2)), " · exploration ", h("b", {}, fmt(r.acquisition.uncertainty, 2)), " · domain weight ", h("b", {}, fmt(r.acquisition.domain_weight, 2))),
            h("div", { class: "comp-bar", style: { marginTop: "4px" }, title: "Share of the acquisition score from performance (blue) and uncertainty (violet)" },
              h("span", { style: { width: pct(r.acquisition.utility / (r.acquisition.utility + r.acquisition.uncertainty * 1.0 + 1e-9), 1), background: "var(--blue)" } }),
              h("span", { style: { flex: 1, background: "var(--violet)" } })))),
        h("div", { class: "small", style: { marginTop: "8px" } }, h("b", {}, "Verify experimentally: "), r.verify.join("; ")),
        h("div", { class: "small muted", style: { marginTop: "4px" } }, `${r.literature.alloys_within_5atpct} published alloy(s) within 5 at.%, ${r.literature.alloys_within_10atpct} within 10 at.%. Nearest: `,
          ...r.literature.nearest.slice(0, 1).map((n) => [n.formula, ` (${fmt(n.distance_atpct, 1)} at.%; `, n.dois[0] ? refLink(n.dois[0]) : "no reference", ")"]))))),
      h("div", { class: "row", style: { marginTop: "12px" } }, h("button", { onClick: () => download("experiment_recommendations.json", JSON.stringify(res, null, 2)) }, "Download plan (JSON)"))),
    panel("How to use these suggestions", null, h("ul", {},
      h("li", {}, "Synthesise the alloy with the selected processing route; record the exact measured composition (EDS/ICP), not just the nominal one."),
      h("li", {}, "Measure the listed properties and the phase constitution (XRD, SEM). Report test standard, temperature and strain rate."),
      h("li", {}, "Add the result to data/raw/manual and retrain: the next round of suggestions will move to the new largest gaps."))));
}
