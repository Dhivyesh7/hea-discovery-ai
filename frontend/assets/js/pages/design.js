import { api } from "../api.js";
import { h, fmt, pct, pageHead, panel, loading, errorBox, empty, store, formulaNode, evidence, download, toast } from "../ui.js";
import { scatter, COLORS } from "../charts.js";
import { periodicTable } from "../ptable.js";

const PROPS = [["ys_T", "Yield strength (tension)", "MPa"], ["uts_T", "Ultimate tensile strength", "MPa"], ["elongation_T", "Tensile elongation", "%"], ["hardness", "Vickers hardness", "HV"], ["ys_C", "Yield strength (compression)", "MPa"]];
const LABEL = Object.fromEntries(PROPS.map(([k, l, u]) => [k, { l, u }]));

const DEFAULT = {
  elements: ["Al", "Co", "Cr", "Fe", "Ni", "Ti", "Mn"],
  bounds: {},
  reqs: [{ prop: "ys_T", op: ">=", value: 800 }, { prop: "uts_T", op: ">=", value: 1000 }, { prop: "elongation_T", op: ">=", value: 15 }, { prop: "hardness", op: "max", value: null }],
  n_min: 4, n_max: 6, processing: "cr_annealed", pareto: ["ys_T", "elongation_T"], kappa: 1.0, generations: 30, pop_size: 70, max_density: "",
};

export async function render(main) {
  const meta = await api.meta();
  const st = store.get("design", structuredClone(DEFAULT));
  if (!meta.processing_presets[st.processing]) st.processing = DEFAULT.processing;
  const out = h("div", {}, empty("Set an element palette and requirements, then generate candidates. The search takes about half a minute and returns ranked hypothetical alloys with a Pareto frontier."));
  const elBox = h("div", { class: "stack" });
  const pt = periodicTable({ elements: meta.elements, selected: new Set(st.elements), compact: true, training: new Set(meta.training_elements), label: "Element palette",
    onToggle: (s) => { st.elements = st.elements.includes(s) ? st.elements.filter((e) => e !== s) : [...st.elements, s].slice(0, 12); pt.redraw(new Set(st.elements)); drawBounds(); save(); } });
  const boundsBox = h("div", { class: "comp-rows" });
  function drawBounds() {
    boundsBox.replaceChildren(h("div", { class: "small muted" }, "Allowed range per element (at.%) — leave the default 0–35 for free choice."),
      ...st.elements.map((e) => {
        const b = st.bounds[e] || [0, 35];
        const lo = h("input", { type: "number", min: 0, max: 100, step: 1, value: b[0], "aria-label": `${e} minimum at.%` });
        const hi = h("input", { type: "number", min: 1, max: 100, step: 1, value: b[1], "aria-label": `${e} maximum at.%` });
        const upd = () => { st.bounds[e] = [+lo.value, +hi.value]; save(); };
        lo.addEventListener("change", upd); hi.addEventListener("change", upd);
        return h("div", { class: "row" }, h("b", { style: { width: "28px" } }, e), lo, h("span", { class: "muted" }, "to"), hi);
      }));
  }
  drawBounds();
  elBox.append(pt, boundsBox);

  const reqBox = h("div", { class: "stack" });
  function drawReqs() {
    reqBox.replaceChildren(...st.reqs.map((r, i) => {
      const p = h("select", { "aria-label": "Property" }, PROPS.map(([k, l]) => h("option", { value: k, selected: k === r.prop || null }, l)));
      const op = h("select", { "aria-label": "Condition" }, [[">=", "at least"], ["<=", "at most"], ["max", "as high as possible"], ["min", "as low as possible"]].map(([v, l]) => h("option", { value: v, selected: v === r.op || null }, l)));
      const val = h("input", { type: "number", value: r.value ?? "", disabled: r.op === "max" || r.op === "min" || null, "aria-label": "Threshold" });
      const unit = h("span", { class: "small muted" }, LABEL[r.prop].u);
      const upd = () => { r.prop = p.value; r.op = op.value; r.value = val.value === "" ? null : +val.value; save(); drawReqs(); };
      [p, op, val].forEach((x) => x.addEventListener("change", upd));
      return h("div", { class: "row" }, p, op, val, unit, h("button", { class: "x", "aria-label": "Remove requirement", onClick: () => { st.reqs.splice(i, 1); save(); drawReqs(); } }, "×"));
    }), h("button", { class: "btn-ghost", onClick: () => { st.reqs.push({ prop: "hardness", op: ">=", value: 400 }); save(); drawReqs(); } }, "Add requirement"));
  }
  drawReqs();

  const sel = (opts, v, f) => { const s = h("select", {}, opts.map(([k, l]) => h("option", { value: k, selected: k === v || null }, l))); s.addEventListener("change", () => { f(s.value); save(); }); return s; };
  const num = (v, f, attrs = {}) => { const i = h("input", { type: "number", value: v, ...attrs }); i.addEventListener("change", () => { f(i.value); save(); }); return i; };
  const settings = h("div", { class: "stack" },
    h("div", { class: "field-row" },
      h("label", {}, "Processing route", sel(Object.entries(meta.processing_presets).map(([k, v]) => [k, v.label]), st.processing, (v) => (st.processing = v))),
      h("label", {}, "Elements per alloy", h("div", { class: "row" }, num(st.n_min, (v) => (st.n_min = +v), { min: 2, max: 10 }), "to", num(st.n_max, (v) => (st.n_max = +v), { min: 2, max: 10 }))),
      h("label", {}, "Max. density (g/cm³)", num(st.max_density, (v) => (st.max_density = v), { step: 0.1, placeholder: "none" }))),
    h("div", { class: "field-row" },
      h("label", {}, "Trade-off plot: x axis", sel(PROPS.map(([k, l]) => [k, l]), st.pareto[0], (v) => (st.pareto[0] = v))),
      h("label", {}, "y axis", sel(PROPS.map(([k, l]) => [k, l]), st.pareto[1], (v) => (st.pareto[1] = v)))),
    h("label", {}, `Caution with uncertainty (κ = ${st.kappa}): objectives use prediction − κ × uncertainty`, num(st.kappa, (v) => (st.kappa = +v), { min: 0, max: 2, step: 0.25 })),
    h("div", { class: "field-row" }, h("label", {}, "Generations", num(st.generations, (v) => (st.generations = +v), { min: 5, max: 80 })), h("label", {}, "Population", num(st.pop_size, (v) => (st.pop_size = +v), { min: 20, max: 160 }))));

  const btn = h("button", { class: "btn-primary", onClick: run }, "Generate candidates");
  function save() { store.set("design", st); }
  main.append(pageHead("Inverse alloy design", "Describe the properties you need; a multi-objective genetic algorithm (NSGA-II) searches compositions using the property models and their uncertainty."),
    h("div", { class: "split" },
      h("div", { class: "stack" }, panel("Element palette", "Candidates are built only from these elements.", elBox), panel("Requirements", null, reqBox), panel("Search settings", null, settings, h("div", { class: "row", style: { marginTop: "14px" } }, btn))),
      out));
  async function run() {
    if (st.elements.length < 3) { out.replaceChildren(errorBox("Choose at least three elements.")); return; }
    btn.disabled = true; out.replaceChildren(loading(`Evolving ${st.pop_size} alloys over ${st.generations} generations — this takes about half a minute…`));
    const min_atpct = {}, max_atpct = {};
    st.elements.forEach((e) => { const b = st.bounds[e] || [0, 35]; if (b[0] > 0) min_atpct[e] = b[0]; max_atpct[e] = b[1]; });
    try {
      const res = await api.inverse({ elements: st.elements, requirements: st.reqs, min_atpct, max_atpct, n_min: st.n_min, n_max: st.n_max, processing: st.processing,
        pareto: st.pareto, kappa: st.kappa, generations: st.generations, pop_size: st.pop_size, max_density: st.max_density === "" ? null : +st.max_density, n_results: 10 });
      out.replaceChildren(view(res, st, meta));
    } catch (e) { out.replaceChildren(errorBox(e)); }
    btn.disabled = false;
  }
}

function view(res, st, meta) {
  const [xa, ya] = [res.pareto.x, res.pareto.y];
  const pts = res.pareto.cloud.map((p) => ({ x: p.x, y: p.y, r: 2.5, color: p.feasible ? "#8fabd3" : "#c3c9d0", opacity: 0.6, tip: `${p.formula}: ${fmt(p.x)} / ${fmt(p.y)}` }));
  const top = res.candidates.filter((c) => c.predictions[xa] && c.predictions[ya]).map((c) => ({ x: c.predictions[xa].value, y: c.predictions[ya].value, r: 6, color: COLORS.hypothetical, hollow: true, dashed: c.evidence === "hypothetical", strokeWidth: 2, label: c.rank <= 3 ? `#${c.rank}` : null, focusable: true, tip: `#${c.rank} ${c.formula}` }));
  const chart = scatter({ points: [...pts, ...top], xLabel: `${LABEL[xa].l} (${LABEL[xa].u})`, yLabel: `${LABEL[ya].l} (${LABEL[ya].u})`, lines: [{ points: res.pareto.front, color: COLORS.predicted, width: 2 }], height: 380 });
  const cards = res.candidates.map((c) => h("article", { class: `cand${c.evidence === "experimental" ? " known" : ""}` },
    h("div", { class: "row" }, h("b", { style: { fontFamily: "var(--serif)" } }, `#${c.rank}`), formulaNode(c.composition), h("span", { class: "spacer" }), evidence(c.evidence)),
    h("table", { style: { marginTop: "8px" } }, h("tbody", {}, Object.entries(c.predictions).filter(([k]) => k !== "phase").map(([k, p]) => h("tr", {}, h("td", {}, p.label), h("td", { class: "num" }, h("b", {}, fmt(p.value)), ` ${p.unit}`), h("td", { class: "num small muted" }, `90%: ${fmt(p.interval90[0])}–${fmt(p.interval90[1])}`))),
      c.predictions.phase ? h("tr", {}, h("td", {}, "Phase"), h("td", { class: "num", colspan: 2 }, c.predictions.phase.classes.map((cl, i) => `${cl} ${pct(c.predictions.phase.proba[i])}`).join(" · "))) : "",
      h("tr", {}, h("td", {}, "Est. density"), h("td", { class: "num", colspan: 2 }, `${fmt(c.density_rom, 2)} g/cm³`)))),
    h("div", { class: "row small", style: { marginTop: "8px" } }, h("span", {}, `P(all requirements) ${pct(c.p_all_requirements)}`), h("span", { class: "muted" }, `domain score ${fmt(c.domain_score, 2)}`)),
    h("ul", { class: "small", style: { margin: "6px 0", paddingLeft: "18px" } }, c.reasons.map((r) => h("li", {}, r))),
    h("div", { class: "small muted" }, `Nearest published alloy: ${c.nearest_known.formula} (${fmt(c.nearest_known.distance_atpct, 1)} at.% away)`),
    h("div", { class: "row", style: { marginTop: "8px" } },
      h("button", { onClick: () => { store.set("alloy", { comp: c.composition, processing: { ...meta.processing_presets[st.processing], preset: st.processing }, temp: 25 }); location.hash = "#/predict"; } }, "Open in predictor"),
      h("button", { class: "btn-ghost", onClick: () => { const l = store.get("compare", []); l.push({ comp: c.composition }); store.set("compare", l.slice(-6)); toast("Added to comparison"); } }, "Add to comparison"))));
  return h("div", { class: "stack" },
    panel("Strength–ductility trade-off", `${res.n_evaluated} compositions evaluated in ${res.seconds}s; ${res.n_feasible} meet every threshold on the predicted mean. Blue line: Pareto frontier; violet rings: recommended candidates.`,
      chart, h("div", { class: "legend-row" }, h("span", {}, h("i", { style: { background: "#8fabd3" } }), "meets thresholds"), h("span", {}, h("i", { style: { background: "#c3c9d0" } }), "misses a threshold"), h("span", {}, h("i", { style: { background: "#2f5e9e" } }), "Pareto frontier"), h("span", {}, h("i", { style: { border: "1.5px dashed #6a3f96" } }), "recommended (hypothetical)"))),
    panel("Recommended compositions", "Ranked by probability of meeting all requirements × closeness to measured data. These alloys have not been made.",
      h("div", { class: "cand-grid" }, cards),
      h("div", { class: "row", style: { marginTop: "12px" } }, h("button", { onClick: () => download("inverse_design_candidates.json", JSON.stringify(res, null, 2)) }, "Download candidates (JSON)"))),
    panel("Limitations requiring experimental verification", null, h("ul", {}, res.limitations.map((l) => h("li", {}, l)))));
}
