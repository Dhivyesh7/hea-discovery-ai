import { api } from "../api.js";
import { h, refLink, fmt, pct, pageHead, panel, domainBadge, trustBadge, evidence, loading, errorBox, empty, table, tabs, store, formulaNode, download, toast, PROP_ORDER } from "../ui.js";
import { intervalStrip, waterfall, probBar, PHASE_COLORS } from "../charts.js";
import { compositionEditor } from "../ptable.js";

const PNAMES = { hardness: "HV", ys_T: "YS(T) MPa", ys_C: "YS(C) MPa", uts_T: "UTS MPa", elongation_T: "El. %", max_strength_C: "σmax(C) MPa", comp_strain_C: "ε(C) %" };

export const DEFAULT_ALLOY = { comp: { Al: 10, Co: 22.5, Cr: 22.5, Fe: 22.5, Ni: 22.5 }, processing: { preset: "as_cast", route: "melt" }, temp: 25 };

export const DEFAULT_PROCESS = { preset: "as_cast", route: "melt", homogenized: false, hom_T_C: 1200, hot_worked: false, cold_reduction_pct: 0,
  annealed: false, anneal_T_C: 900, anneal_t_h: 1, aged: false, hip: false, cooling: "unspecified", grain_size_um: "" };

export function normaliseProcess(p) {
  if (!p || typeof p === "string") return { ...DEFAULT_PROCESS };
  return { ...DEFAULT_PROCESS, ...p };
}

// What is sent to the API: drop empty optional numbers.
export function processPayload(p) {
  const out = { ...normaliseProcess(p) };
  delete out.preset;
  if (out.grain_size_um === "" || out.grain_size_um == null) delete out.grain_size_um; else out.grain_size_um = +out.grain_size_um;
  return out;
}

export function processingEditor(state, meta) {
  state.processing = normaliseProcess(state.processing);
  const P = state.processing;
  const box = h("div", { class: "stack proc" });
  const presets = meta.processing_presets || {};
  function draw() {
    const preset = h("select", { "aria-label": "Starting point" }, h("option", { value: "custom" }, "Custom"),
      Object.entries(presets).map(([k, v]) => h("option", { value: k, selected: P.preset === k || null }, v.label)));
    preset.addEventListener("change", () => {
      if (preset.value !== "custom") Object.assign(P, { ...DEFAULT_PROCESS, ...presets[preset.value], preset: preset.value });
      delete P.label; draw();
    });
    const touch = () => { P.preset = "custom"; };
    const chk = (key, label, ...extra) => {
      const c = h("input", { type: "checkbox", checked: P[key] || null });
      c.addEventListener("change", () => { P[key] = c.checked; touch(); draw(); });
      return h("div", { class: "proc-row" }, h("label", { class: "check" }, c, label), P[key] ? extra : "");
    };
    const num = (key, unit, attrs = {}) => {
      const i = h("input", { type: "number", value: P[key], "aria-label": `${key} ${unit}`, ...attrs });
      i.addEventListener("change", () => { P[key] = i.value === "" ? "" : +i.value; touch(); });
      return h("span", { class: "inline-num" }, i, h("span", { class: "small muted" }, unit));
    };
    const route = h("div", { class: "seg", role: "group", "aria-label": "Production route" },
      [["melt", "Melt & cast"], ["powder", "Powder"], ["am", "Additive"], ["other", "Other"]].map(([k, l]) =>
        h("button", { type: "button", "aria-pressed": P.route === k ? "true" : "false", onClick: () => { P.route = k; touch(); draw(); } }, l)));
    const cool = h("select", { "aria-label": "Cooling" }, [["unspecified", "Not specified"], ["water", "Water quench"], ["oil", "Oil quench"], ["air", "Air cool"], ["furnace", "Furnace cool"]]
      .map(([k, l]) => h("option", { value: k, selected: P.cooling === k || null }, l)));
    cool.addEventListener("change", () => { P.cooling = cool.value; touch(); });
    box.replaceChildren(
      h("label", {}, "Start from a typical route", preset),
      h("div", {}, h("div", { class: "small", style: { marginBottom: "4px" } }, "Production route"), route),
      chk("homogenized", "Homogenised", "at", num("hom_T_C", "°C", { step: 25, min: 400, max: 2000 })),
      chk("hot_worked", "Hot worked (rolled, forged or extruded)"),
      h("div", { class: "proc-row" }, h("span", { class: "check" }, "Cold reduction"), num("cold_reduction_pct", "% (0 = none)", { step: 5, min: 0, max: 99 })),
      chk("annealed", "Annealed / recrystallised", "at", num("anneal_T_C", "°C", { step: 25, min: 200, max: 1800 }), "for", num("anneal_t_h", "h", { step: 0.5, min: 0.01 })),
      chk("aged", "Aged (precipitation heat treatment)"),
      chk("hip", "Hot isostatic pressing (HIP)"),
      h("div", { class: "field-row" }, h("label", {}, "Cooling after heat treatment", cool),
        h("label", {}, "Grain size, if known (µm)", num("grain_size_um", "", { step: 1, min: 0.05, placeholder: "—" }))),
      h("p", { class: "small muted", style: { margin: 0 } }, coverageNote(meta)));
  }
  draw();
  return box;
}

function coverageNote(meta) {
  const c = meta.processing_coverage;
  if (!c) return "";
  const pctTxt = (x) => `${Math.round(x * 100)}%`;
  return `Route steps (homogenise, roll, anneal, age, HIP, quench) are model inputs, reported for ${pctTxt(c.detail)} of training records; grain size for ${pctTxt(c.grain)}. ` +
    (c.anneal > 0.01 ? `Annealing temperature/time and cold reduction are reported for ${pctTxt(c.anneal)}.` : "Annealing temperature/time and cold-reduction values are recorded but not yet in the training data, so for now only the presence of each step affects predictions.");
}

export function settingsControls(state, meta) {
  const temp = h("input", { type: "number", value: state.temp, step: 25, min: -196, max: 1600 });
  temp.addEventListener("change", () => (state.temp = +temp.value));
  return h("div", { class: "stack" }, processingEditor(state, meta), h("label", {}, "Compression test temperature (°C)", temp));
}

export function processLabel(p) {
  return { CAST: "As-cast", ANNEAL: "Cast + heat treated", WROUGHT: "Wrought (rolled/forged)", POWDER: "Powder metallurgy", OTHER: "Additive / other" }[p] || p;
}

export async function render(main) {
  const meta = await api.meta();
  const state = store.get("alloy", structuredClone(DEFAULT_ALLOY));
  const out = h("div");
  const runBtn = h("button", { class: "btn-primary", onClick: run }, "Predict properties");
  main.append(
    pageHead("Alloy predictor", "Choose elements and amounts in atomic percent. Every value comes with a calibrated interval, a data-domain check and the published evidence behind it."),
    h("div", { class: "split" },
      h("div", { class: "stack" },
        panel("Composition", null, compositionEditor({ meta, state, onChange: () => store.set("alloy", state) })),
        panel("Processing history", "How the alloy was made sets its microstructure. Tensile properties and hardness are predicted at room temperature; compressive yield strength also uses the test temperature.",
          settingsControls(state, meta), h("div", { class: "row", style: { marginTop: "14px" } }, runBtn))),
      out));
  async function run() {
    const total = Object.values(state.comp).reduce((a, b) => a + b, 0);
    if (Object.keys(state.comp).length < 2 || total <= 0) { out.replaceChildren(errorBox("Choose at least two elements with non-zero amounts.")); return; }
    store.set("alloy", state);
    runBtn.disabled = true;
    out.replaceChildren(loading("Predicting properties and computing explanations…"));
    try {
      const res = await api.predict({ composition: state.comp, processing: processPayload(state.processing), temperature_C: state.temp, explain: true });
      out.replaceChildren(renderResult(res.results[0], meta, state));
    } catch (e) { out.replaceChildren(errorBox(e)); }
    runBtn.disabled = false;
  }
  if (Object.keys(state.comp).length >= 2) run();
  else out.append(empty("Pick elements on the periodic table to begin."));
}

export function renderResult(r, meta, state) {
  const wrap = h("div", { class: "stack" });
  const measuredBy = {};
  r.measured.filter((m) => m.property !== "phase").forEach((m) => {
    const k = m.property + (m.test_mode ? "_" + m.test_mode : "");
    (measuredBy[k] ||= []).push(m);
  });
  const head = h("div", { class: "result-head" },
    h("div", {}, formulaNode(r.composition), h("div", { class: "row small muted", style: { marginTop: "4px" } },
      `${r.processing_label} · ${Object.keys(r.composition).length} elements`, domainBadge(r.overall_domain),
      r.measured.length ? evidence("experimental") : evidence("prediction"))),
    h("div", { class: "row no-print" },
      h("button", { onClick: () => addToCompare(r) }, "Add to comparison"),
      h("a", { class: "btn", href: "#/applications" }, "Application suitability"),
      h("button", { onClick: async (e) => { e.target.disabled = true; try { download(`HEA_report_${r.comp_key}.pdf`, await api.report({ composition: r.composition, processing: r.processing_spec, temperature_C: r.temperature_C })); } catch (err) { toast(err.message); } e.target.disabled = false; } }, "Download PDF report")));
  const warn = r.warnings.length ? h("div", { class: "callout" }, r.warnings.map((w) => h("div", {}, w))) : "";
  const measuredNote = r.measured.length
    ? h("div", { class: "callout info" }, `This exact composition has ${r.measured.length} published record(s). Triangles on the strips are measured values; bars are model predictions.`)
    : h("div", { class: "callout info" }, "No published measurement of this exact composition is in the dataset — all values below are model predictions.");

  const props = h("div", { class: "props" });
  PROP_ORDER.forEach((k) => {
    const p = r.properties[k]; if (!p) return;
    const meas = (measuredBy[k] || []).filter((m) => k !== "ys_C" || Math.abs((m.test_temp_C ?? 25) - r.temperature_C) <= 50).map((m) => m.value);
    props.append(h("div", { class: "prop" },
      h("div", { class: "name" }, p.label, h("small", {}, p.conditions.split(",").slice(0, 2).join(","))),
      intervalStrip({ value: p.value, i68: p.interval68, i90: p.interval90, i95: p.interval95, measured: meas, unit: p.unit }),
      h("div", { class: "val" }, h("b", {}, fmt(p.value)), ` ${p.unit}`, h("div", { class: "small muted" }, `90%: ${fmt(p.interval90[0])}–${fmt(p.interval90[1])}`),
        h("div", { style: { marginTop: "4px" } }, trustBadge(p.trust)))));
  });
  const reliability = table([
    { label: "Property", render: (p) => h("span", {}, p.label, h("span", { class: "reasons" }, [p.trust.message, ...p.applicability.reasons].join(" "))) },
    { label: "Data domain", render: (p) => domainBadge(p.applicability.status) },
    { label: "Nearest measured alloy", num: true, render: (p) => `${fmt(p.applicability.composition_distance_atpct, 1)} at.%` },
    { label: "Model accuracy on new alloys", render: (p) => p.model_quality },
    { label: "Confidence", render: (p) => trustBadge(p.trust) },
  ], PROP_ORDER.map((k) => r.properties[k]).filter(Boolean));

  wrap.append(panel(null, null, head, warn, measuredNote,
    h("div", { class: "legend-row", style: { margin: "6px 0 12px" } },
      h("span", {}, h("i", { style: { background: "#8fabd3" } }), "68% interval"), h("span", {}, h("i", { style: { background: "#c4d4ea" } }), "90%"),
      h("span", {}, h("i", { style: { background: "#e7eef8" } }), "95%"), h("span", {}, h("i", { style: { background: "#2f5e9e", width: "3px" } }), "Prediction"),
      h("span", {}, h("i", { style: { background: "#1d232b", clipPath: "polygon(50% 0,100% 100%,0 100%)" } }), "Published measurement")),
    props));
  wrap.append(panel("How far can you trust each number?", "Applicability-domain checks compare this alloy with the measured alloys each model learned from.", reliability));

  if (r.phase) {
    const ph = r.phase;
    wrap.append(panel("Predicted phase constitution", `Classifier accuracy on unseen alloys is ${ph.model_quality}; empirical VEC rule says: ${r.empirical_rules.vec_rule}.`,
      probBar({ classes: ph.classes, proba: ph.proba }),
      h("div", { class: "legend-row", style: { marginTop: "6px" } }, ph.classes.map((c, i) => h("span", {}, h("i", { style: { background: PHASE_COLORS[c] } }), `${c} ${pct(ph.proba[i])}`))),
      h("p", { class: "small muted", style: { marginTop: "8px" } }, "IM-containing = an ordered or intermetallic phase (B2, L1₂, Laves, σ, …) was reported. Probabilities come from a classifier trained on reported microstructures and depend on processing.")));
  }

  if (r.calphad) wrap.append(calphadPanel(r));

  if (r.explanations) {
    const box = h("div");
    const keys = PROP_ORDER.filter((k) => r.explanations[k]);
    const show = (k) => {
      const ex = r.explanations[k], p = r.properties[k];
      const pos = ex.contributions.filter((c) => c.shap > 0).slice(0, 3).map((c) => c.feature);
      const neg = ex.contributions.filter((c) => c.shap < 0).slice(0, 3).map((c) => c.feature);
      box.replaceChildren(
        waterfall({ base: ex.base_value, contributions: ex.contributions, rest: ex.rest, prediction: ex.prediction, unit: p.unit }),
        h("p", { class: "small", style: { marginTop: "8px" } }, `Raising the prediction: ${pos.join(", ") || "—"}. Lowering it: ${neg.join(", ") || "—"}.`),
        h("p", { class: "small muted" }, `Method: ${ex.method}. Contributions are relative to the average training alloy and describe the model, not proven physical causes.`));
    };
    wrap.append(panel("Why the model predicts this", "SHAP contributions of composition and physical descriptors.", tabs(keys.map((k) => ({ key: k, label: r.properties[k].label })), show), box));
    show(keys[0]);
  }

  const d = r.descriptors;
  const dk = ["s_mix", "delta", "h_mix", "omega", "d_chi", "vec_mean", "tm_mean", "density_rom", "lambda_param", "min_pair_h"];
  wrap.append(panel("Physical descriptors", "Computed from elemental data; these are model inputs, not measurements.",
    h("div", { class: "kv" }, dk.map((k) => h("div", { title: meta.descriptors[k].note }, h("b", {}, fmt(d[k].value, Math.abs(d[k].value) < 10 ? 2 : 0)), h("span", {}, `${d[k].label}${d[k].unit ? " (" + d[k].unit + ")" : ""}`)))),
    h("p", { class: "small muted", style: { marginTop: "10px" } }, "Solid-solution criteria (Yang & Zhang 2012; Guo 2011): ",
      Object.entries(r.empirical_rules.solid_solution_criteria).map(([k, v]) => `${k.replaceAll("_", " ")} ${v ? "✓" : "✗"}`).join(" · "))));

  if (r.physics) {
    const ph = r.physics, vec = r.descriptors.vec_mean.value;
    const lattice = vec >= 8 ? "FCC" : vec < 6.87 ? "BCC" : "FCC/BCC (mixed region, average of both)";
    const ml = r.properties.ys_T, mlc = r.properties.ys_C;
    const alWarn = (r.composition.Al || 0) >= 1 && vec >= 6.87
      ? h("div", { class: "callout", style: { marginTop: "10px" } }, "This alloy contains Al in an FCC/mixed lattice. The physics estimate is known to overstate Al's misfit (its pure-metal atomic volume is larger than its volume inside these alloys), so read it as an upper bound; the ML value is more reliable here.")
      : "";
    wrap.append(panel("Physics cross-check", "An independent estimate from dislocation theory, not fitted to the data.",
      h("div", { class: "kv" },
        h("div", {}, h("b", {}, `${fmt(ph.phys_ss_vec.value)} MPa`), h("span", {}, `Solid-solution strength at 25 °C (${lattice} model)`)),
        ml ? h("div", {}, h("b", {}, `${fmt(ml.value)} MPa`), h("span", {}, "ML yield strength, tension")) : "",
        mlc ? h("div", {}, h("b", {}, `${fmt(mlc.value)} MPa`), h("span", {}, `ML yield strength, compression at ${fmt(r.temperature_C)} °C`)) : "",
        h("div", {}, h("b", {}, `${fmt(ph.phys_G_mean.value)} GPa`), h("span", {}, "Mean shear modulus")),
        h("div", {}, h("b", {}, fmt(ph.phys_dG.value, 2)), h("span", {}, "Shear-modulus mismatch"))),
      h("p", { class: "small muted", style: { marginTop: "10px" } },
        "Reduced-form Varvenne–Curtin (FCC) and Maresca–Curtin (BCC) solid-solution models with elemental volumes and moduli. They estimate lattice friction from atomic misfit only, so grain-size, precipitation and work-hardening contributions are not included; agreement is usually good for single-phase BCC refractory alloys and rougher for FCC alloys containing Al."), alWarn));
  }

  wrap.append(panel("Similar published alloys", "Nearest measured compositions in the dataset (L1 distance in atomic fraction space).", table([
    { label: "Alloy", render: (s) => h("a", { href: `#/literature?near=${encodeURIComponent(s.formula)}` }, s.formula) },
    { label: "Distance", num: true, render: (s) => `${fmt(s.distance_atpct, 1)} at.%` },
    { label: "Measured (median)", render: (s) => h("span", { class: "small" }, Object.entries(s.properties).map(([k, v]) => `${PNAMES[k] || k} ${fmt(v.median)}${v.n > 1 ? ` (n=${v.n})` : ""}`).join("; ") || "phase only") },
    { label: "Phases", render: (s) => Object.keys(s.phases).join(", ") || "–" },
    { label: "Papers", render: (s) => h("span", { class: "small" }, s.dois.slice(0, 2).map((d) => h("div", { style: { whiteSpace: "nowrap" } }, refLink(d)))) },
  ], r.similar_alloys)));

  if (r.measured.length) {
    wrap.append(panel("Published measurements of this composition", null, table([
      { label: "Property", render: (m) => m.property + (m.test_mode ? ` (${m.test_mode === "T" ? "tension" : "compression"})` : "") },
      { label: "Value", num: true, render: (m) => (m.property === "phase" ? m.microstructure_raw : `${fmt(m.value)} ${m.unit}`) },
      { label: "Test temp.", num: true, render: (m) => (m.test_temp_C == null ? "–" : `${fmt(m.test_temp_C)} °C`) },
      { label: "Processing", render: (m) => m.processing_raw || "–" },
      { label: "Source", render: (m) => refLink(m.doi, m.title || m.doi) },
    ], r.measured.slice(0, 40))));
  }
  return wrap;
}

export function addToCompare(r) {
  const list = store.get("compare", []);
  if (list.find((x) => JSON.stringify(x.comp) === JSON.stringify(r.composition))) { toast("Already in the comparison"); return; }
  list.push({ comp: r.composition });
  store.set("compare", list.slice(-6));
  toast(`Added ${Object.keys(r.composition).join("")} to the comparison`);
}

const CAL_LABEL = { FCC: "FCC", BCC: "BCC (disordered)", B2: "B2 (ordered BCC)", HCP: "HCP", SIGMA: "σ (sigma)", LAVES: "Laves", MU: "μ (mu)", OTHER_IM: "Other intermetallics", LIQ: "Liquid" };
const CAL_COLOR = { FCC: "#2f5e9e", BCC: "#4f9a7a", B2: "#8bc3a8", HCP: "#b38a3d", SIGMA: "#b5523b", LAVES: "#c97a63", MU: "#8a5a8f", OTHER_IM: "#6b6b6b", LIQ: "#d9b44a" };

function calphadPanel(r) {
  const c = r.calphad;
  const used = Object.values(r.properties).filter((p) => p.uses_calphad).map((p) => p.label);
  if (!c.available) {
    return panel("CALPHAD phase equilibrium", "Thermodynamic calculation from the open SGTE binary database.", h("p", { class: "small muted" }, c.message));
  }
  const bar = (t) => {
    const ph = c.phases[t] || {};
    const keys = Object.keys(ph).sort((a, b) => ph[b] - ph[a]);
    return h("div", { style: { marginBottom: "10px" } },
      h("div", { class: "small", style: { marginBottom: "4px" } }, `${t} °C`),
      h("div", { style: { display: "flex", height: "16px", borderRadius: "3px", overflow: "hidden", background: "var(--line, #e3e6ea)" } },
        keys.map((k) => h("div", { title: `${CAL_LABEL[k] || k}: ${pct(ph[k])}`, style: { width: `${100 * ph[k]}%`, background: CAL_COLOR[k] || "#999" } }))),
      h("div", { class: "legend-row", style: { marginTop: "4px" } }, keys.map((k) => h("span", {}, h("i", { style: { background: CAL_COLOR[k] || "#999" } }), `${CAL_LABEL[k] || k} ${pct(ph[k])}`))));
  };
  return panel("CALPHAD phase equilibrium", `Equilibrium phases calculated with pycalphad from the open SGTE binary collection (${c.source === "live" ? "calculated now" : "pre-computed"}).`,
    bar("700"), bar("1000"),
    h("div", { class: "kv", style: { marginTop: "6px" } },
      h("div", {}, h("b", {}, c.solidus_est_C == null ? "> 3000 °C" : `≈ ${fmt(c.solidus_est_C)} °C`), h("span", {}, "First liquid on heating (200 °C steps; true value up to 200 °C lower)")),
      h("div", {}, h("b", {}, used.length ? used.join(", ") : "none"), h("span", {}, "Predictions above that use these results as inputs"))),
    h("p", { class: "small muted", style: { marginTop: "8px" } }, c.caveat));
}
