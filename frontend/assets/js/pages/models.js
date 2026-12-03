import { api } from "../api.js";
import { h, fmt, pct, pageHead, panel, loading, errorBox, table, tabs } from "../ui.js";
import { scatter, groupedBars, confusion, hbars, COLORS } from "../charts.js";

const SCHEMES = [["composition_grouped_nested", "New alloys (nested, grouped by composition)", COLORS.predicted],
  ["publication_grouped", "New papers (grouped by DOI)", COLORS.bronze], ["system_grouped", "New alloy systems (grouped by element set)", COLORS.violet],
  ["random_kfold_leaky", "Random split (leaky, for contrast only)", "#b9c1c9"]];

export async function render(main) {
  main.append(loading("Loading validation results…"));
  const [m, imp] = await Promise.all([api.metrics(), api.importance().catch(() => ({}))]);
  main.replaceChildren(pageHead("Model performance", "How well each model predicts alloys it has never seen. No score on this page comes from training data."));
  const keys = Object.keys(m.targets);
  const regs = keys.filter((k) => m.targets[k].spec.kind === "regression");
  main.append(summary(m, regs));
  if (m.blind_test) main.append(blindPanel(m.blind_test));
  if (m.calphad) main.append(calphadPanel(m));
  if (m.risk_coverage) main.append(riskPanel(m));
  main.append(literaturePanel(m));
  const box = h("div");
  main.append(panel("Details by property", null, tabs(keys.map((k) => ({ key: k, label: m.targets[k].spec.label })), (k) => show(k)), box));
  async function show(k) {
    box.replaceChildren(loading());
    try { box.replaceChildren(await detail(k, m.targets[k], imp[k])); } catch (e) { box.replaceChildren(errorBox(e)); }
  }
  show(keys[0]);
  main.append(panel("Validation protocol", null, h("ul", {},
    h("li", {}, "Outer loop: 5-fold GroupKFold on composition — all records of an alloy (from any paper) sit in the same fold, so test alloys are truly unseen."),
    h("li", {}, `Inner loop: randomised hyper-parameter search (${m.n_iter} draws per learner and fold) with 3-fold composition-grouped CV on the outer training data only.`),
    h("li", {}, "Learner selection: lowest nested-CV MAE (balanced accuracy for phases). The chosen configuration is re-tuned on all data for the deployed model."),
    h("li", {}, "Extra checks: grouped by publication (new labs), by alloy system (new element sets), and a random split that shows how leakage inflates scores."),
    h("li", {}, "Uncertainty: normalised split-conformal intervals from out-of-fold residuals; coverage verified on held-out halves of the alloy groups."))));
}

function summary(m, regs) {
  const rows = regs.map((k) => ({ k, t: m.targets[k], v: m.targets[k].validation.composition_grouped_nested, c: m.targets[k].uncertainty.heldout_group_coverage, nf: (m.noise_floor || {})[k] }));
  return panel("The 95 % question", "Is ~95 % predictive reliability achieved? Measured honestly on unseen alloys, these are the numbers. The calibrated 90/95 % intervals do contain the true value at the promised rate, but point predictions within ±10 % are far rarer.",
    table([
      { label: "Property", render: (r) => r.t.spec.label },
      { label: "R²", num: true, render: (r) => fmt(r.v.r2, 2) },
      { label: "MAE", num: true, render: (r) => `${fmt(r.v.mae)} ${r.t.spec.unit}` },
      { label: "Within ±10 %", num: true, render: (r) => pct(r.v.within_10pct) },
      { label: "Within ±20 %", num: true, render: (r) => pct(r.v.within_20pct) },
      { label: "Within tolerance", num: true, render: (r) => `${pct(r.v.within_abs_tol)} (±${fmt(r.v.abs_tolerance)} ${r.t.spec.unit})` },
      { label: "95 % interval coverage", num: true, render: (r) => `${pct(r.c["0.95"].mean, 1)}` },
      ...(m.previous ? [{ label: "MAE: first version → now", num: true, render: (r) => (m.previous[r.k] ? `${fmt(m.previous[r.k].mae)} → ${fmt(r.v.mae)}` : "–") }] : []),
      { label: "Scatter between repeat measurements", num: true, render: (r) => (r.nf && r.nf.n_groups ? `${fmt(r.nf.mean_abs_dev)} ${r.t.spec.unit}` : "–") },
    ], rows),
    h("p", { class: "small", style: { marginTop: "10px" } }, "The last column is the mean deviation between published measurements of the same composition and processing class. Model errors are of the same order, so the literature data themselves limit point accuracy at this level of processing detail."),
    m.external ? h("div", { class: "callout info", style: { marginTop: "10px" } }, h("b", {}, "External check: "),
      `${m.external.n_unseen_alloys} alloys from an independent dataset (${m.external.dataset}) that the model never saw. Hardness error ${fmt(m.external.metrics.mae)} HV; `,
      `the measured value fell inside the 90 % interval for ${pct(m.external.interval_coverage["90"])} of them, matching the promised rate.`) : "",
    h("p", { class: "small muted", style: { marginTop: "10px" } }, "Apart from the three-alloy blind test below, no alloys designed by this platform have been made and tested, so no claim of 95 % accuracy is made. Use the Next-experiment assistant to design that validation."));
}

async function detail(k, t, imp) {
  const isClf = t.spec.kind === "classification";
  const cands = Object.entries(t.candidates);
  const candTable = table([
    { label: "Learner", render: ([n]) => n.replaceAll("_", " ") + (n === t.selected ? " (selected)" : "") },
    ...(isClf ? [{ label: "Balanced acc.", num: true, render: ([, v]) => fmt(v.metrics.balanced_accuracy, 3) }, { label: "Accuracy", num: true, render: ([, v]) => fmt(v.metrics.accuracy, 3) }, { label: "Macro F1", num: true, render: ([, v]) => fmt(v.metrics.macro_f1, 3) }]
      : [{ label: "MAE", num: true, render: ([, v]) => fmt(v.metrics.mae, 1) }, { label: "RMSE", num: true, render: ([, v]) => fmt(v.metrics.rmse, 1) }, { label: "R²", num: true, render: ([, v]) => fmt(v.metrics.r2, 3) }, { label: "Within ±20 %", num: true, render: ([, v]) => pct(v.metrics.within_20pct) }]),
    { label: "Run time", num: true, render: ([, v]) => `${fmt(v.seconds)} s` },
  ], cands, { rowClass: ([n]) => (n === t.selected ? "best" : "") });
  const metric = isClf ? "balanced_accuracy" : "r2";
  const schemes = groupedBars({ groups: SCHEMES.map((s) => s[1]), series: [{ name: isClf ? "balanced accuracy" : "R²", color: COLORS.predicted, values: SCHEMES.map(([s]) => t.validation[s][metric]) }], height: 250, yMax: 1, valueFmt: (v) => fmt(v, 2) });
  const head = h("p", {}, `${fmt(t.n_records)} records · ${fmt(t.n_alloys)} alloys · ${fmt(t.n_dois)} papers. ${t.spec.description}`);
  const parts = [head, h("div", { class: "grid grid-2" }, h("div", {}, h("h3", {}, "Learner comparison (nested CV)"), candTable), h("div", {}, h("h3", {}, `${isClf ? "Balanced accuracy" : "R²"} under different splits`), schemes))];
  if (isClf) {
    const v = t.validation.composition_grouped_nested;
    parts.push(h("div", { class: "grid grid-2", style: { marginTop: "16px" } },
      h("div", {}, h("h3", {}, "Confusion matrix (unseen alloys)"), confusion({ labels: v.labels, matrix: v.confusion_matrix })),
      h("div", {}, h("h3", {}, "Against the classic VEC rule"), h("p", { class: "small" }, `The empirical rule (FCC if VEC ≥ 8, BCC if VEC < 6.87) reaches balanced accuracy ${fmt(t.vec_rule_baseline.balanced_accuracy, 2)} on the same data (it cannot predict intermetallic-containing alloys); the ML classifier reaches ${fmt(v.balanced_accuracy, 2)}.`),
        table([{ label: "Class", key: "c" }, { label: "Records", num: true, key: "n" }, { label: "Recall (ML)", num: true, render: (r) => pct(r.r) }],
          v.labels.map((c) => ({ c, n: v.class_counts[c], r: v.recall_by_class[c] }))))));
  } else {
    const oof = (await api.oof(k)).rows;
    const pts = oof.map((r) => ({ x: r.y, y: r.pred, lo: r.lo90, hi: r.hi90, r: 2.6, color: COLORS.predicted, opacity: 0.45, tip: `${r.comp_key}: measured ${fmt(r.y)}, predicted ${fmt(r.pred)} (doi:${r.doi})` }));
    const u = t.uncertainty.heldout_group_coverage;
    const v = t.validation.composition_grouped_nested;
    parts.push(h("div", { class: "grid grid-2", style: { marginTop: "16px" } },
      h("div", {}, h("h3", {}, "Measured vs predicted for unseen alloys"), scatter({ points: pts, xLabel: `Measured (${t.spec.unit})`, yLabel: `Predicted (${t.spec.unit})`, diagonal: true, errorBars: true, height: 380 }),
        h("p", { class: "small muted" }, "Each point is a published measurement predicted by a model that never saw that alloy. Faint vertical lines are 90 % intervals.")),
      h("div", { class: "stack" },
        h("h3", {}, "Error and tolerance"),
        h("div", { class: "kv" }, [[fmt(v.mae, 1) + " " + t.spec.unit, "Mean absolute error"], [fmt(v.rmse, 1) + " " + t.spec.unit, "RMSE"], [fmt(v.r2, 3), "R²"], [pct(v.median_rel_error), "Median relative error"],
          [pct(v.within_10pct), "Within ±10 %"], [pct(v.within_20pct), "Within ±20 %"], [pct(v.within_abs_tol), `Within ±${fmt(v.abs_tolerance)} ${t.spec.unit}`], [fmt(v.bias, 1), "Mean bias"]].map(([a, b]) => h("div", {}, h("b", {}, a), h("span", {}, b)))),
        h("h3", {}, "Are the intervals honest?"),
        table([{ label: "Nominal level", render: ([l]) => pct(+l) }, { label: "Coverage on held-out alloys", num: true, render: ([, c]) => `${pct(c.mean, 1)} ± ${pct(c.std, 1)}` }], Object.entries(u)),
        h("p", { class: "small muted" }, "Calibrated on half of the alloy groups, measured on the other half, repeated 30 times."))));
  }
  if (imp && Object.keys(imp).length) {
    const items = Object.entries(imp).slice(0, 14).map(([f, v]) => ({ label: f, value: v }));
    parts.push(h("div", { style: { marginTop: "16px", maxWidth: "720px" } }, h("h3", {}, "Global feature importance (mean |SHAP|)"), hbars({ items, unit: t.spec.unit, labelWidth: 230, valueFmt: (x) => fmt(x, isClf ? 3 : 1) })));
  }
  return h("div", {}, parts);
}

function blindPanel(b) {
  const s = b.summary;
  return panel("Blind test: alloys published after training",
    `${s.n_alloys} new alloys made and tested by Yuan et al. (2026), never seen by the models. ${pct(s.inside90)} of measured values fall inside the 90 % interval and every phase is predicted correctly, but the models under-predict these strong alloys by ${fmt(Math.abs(s.mean_signed_error_pct), 0)} % on average.`,
    table([
      { label: "Alloy", key: "alloy" },
      { label: "Property", render: (r) => r.label },
      { label: "Measured", num: true, render: (r) => `${fmt(r.measured)} ${r.unit}` },
      { label: "Predicted", num: true, render: (r) => `${fmt(r.predicted)} ${r.unit}` },
      { label: "90 % interval", num: true, render: (r) => `${fmt(r.interval90[0])}–${fmt(r.interval90[1])}` },
      { label: "Error", num: true, render: (r) => `${r.error_pct > 0 ? "+" : ""}${fmt(r.error_pct, 1)} %` },
      { label: "Physics estimate", num: true, render: (r) => (r.property.startsWith("ys") ? `${fmt(r.physics_ss_MPa)} MPa` : "–") },
      { label: "Data domain", render: (r) => r.domain },
    ], b.rows),
    h("p", { class: "small muted", style: { marginTop: "8px" } }, "Tree ensembles cannot predict above the strongest alloys they have seen, so very strong new alloys are pulled toward the average. Source: doi:10.3389/fmats.2026.1933571."));
}

function riskPanel(m) {
  const rows = Object.entries(m.risk_coverage).map(([k, v]) => ({ k, v, t: m.targets[k] }));
  return panel("Does the uncertainty flag the risky predictions?",
    "Error when only the most confident share of predictions is kept, compared with keeping a random 80 %. Falling error means the uncertainty estimate correctly identifies the less reliable predictions.",
    table([
      { label: "Property", render: (r) => r.t.spec.label },
      { label: "All", num: true, render: (r) => `${fmt(r.v["1.0"])} ${r.t.spec.unit}` },
      { label: "Most confident 90 %", num: true, render: (r) => fmt(r.v["0.9"]) },
      { label: "80 %", num: true, render: (r) => fmt(r.v["0.8"]) },
      { label: "70 %", num: true, render: (r) => fmt(r.v["0.7"]) },
      { label: "Random 80 %", num: true, render: (r) => fmt(r.v.random_80) },
    ], rows));
}

function literaturePanel(m) {
  const T = m.targets;
  const rows = [
    { w: "This project — hardness", d: `${T.hardness.n_records} records`, rs: T.hardness.validation.random_kfold_leaky.r2, nc: T.hardness.validation.composition_grouped_nested.r2, sys: T.hardness.validation.system_grouped.r2 },
    { w: "Yuan et al. 2026 — hardness", d: "263 records", rs: 0.881, nc: 0.816, sys: 0.768 },
    { w: "This project — yield strength, compression", d: `${T.ys_C.n_records} records`, rs: T.ys_C.validation.random_kfold_leaky.r2, nc: T.ys_C.validation.composition_grouped_nested.r2, sys: T.ys_C.validation.system_grouped.r2 },
    { w: "This project — yield strength, tension", d: `${T.ys_T.n_records} records`, rs: T.ys_T.validation.random_kfold_leaky.r2, nc: T.ys_T.validation.composition_grouped_nested.r2, sys: T.ys_T.validation.system_grouped.r2 },
    { w: "Yuan et al. 2026 — yield strength (tension + compression)", d: "214 records", rs: 0.856, nc: 0.790, sys: 0.735 },
    { w: "Lee et al. 2026 — yield strength", d: "181 records", rs: 0.85, nc: null, sys: null },
  ];
  return panel("How this compares with published models",
    "R² for three ways of testing. Random splits put measurements of the same alloy in both training and test sets and inflate scores; unseen-alloy and unseen-system splits are the honest tests. Datasets differ, so compare within each column only.",
    table([
      { label: "Model", key: "w" }, { label: "Data", key: "d" },
      { label: "Random split", num: true, render: (r) => fmt(r.rs, 2) },
      { label: "Unseen alloys", num: true, render: (r) => (r.nc == null ? "not reported" : fmt(r.nc, 2)) },
      { label: "Unseen alloy systems", num: true, render: (r) => (r.sys == null ? "not reported" : fmt(r.sys, 2)) },
    ], rows),
    h("p", { class: "small muted", style: { marginTop: "8px" } }, "Yuan et al., Front. Mater. 13 (2026) doi:10.3389/fmats.2026.1933571 (Table 6; their 'composition-cluster' split is listed under unseen alloys). Lee et al., Materials 19, 196 (2026): random 80/20 split of 181 points from the Borg 2020 dataset."));
}

function calphadPanel(m) {
  const c = m.calphad;
  const lab = { hardness: "Vickers hardness", ys_T: "Yield strength (tension)", uts_T: "Ultimate tensile strength", elongation_T: "Tensile elongation", ys_C: "Yield strength (compression)", phase: "Phase class" };
  const val = c.validation[0];
  return panel("CALPHAD phase calculations",
    `Equilibrium phases for ${c.status.precomputed_alloys} alloys from a database merged from the open SGTE binary collection (Hallstedt 2025; 105 element pairs, 15 elements). At 1000 °C the calculated phase class matches the reported microstructure for ${pct(val.agreement)} of ${val.n} records (always guessing the commonest class: ${pct(val.majority_class_baseline)}).`,
    h("h4", { style: { margin: "6px 0" } }, "Does adding CALPHAD results improve the models?"),
    table([
      { label: "Property", render: (r) => lab[r.target] || r.target },
      { label: "Without", num: true, render: (r) => fmt(r.current, r.target === "phase" ? 3 : 1) },
      { label: "With CALPHAD", num: true, render: (r) => fmt(r.compact, r.target === "phase" ? 3 : 1) },
      { label: "Change", num: true, render: (r) => `${r.change_pct > 0 ? "+" : ""}${fmt(r.change_pct, 1)} %` },
      { label: "Repeats better", num: true, render: (r) => `${r.repeats_improved} / 3` },
      { label: "Used", render: (r) => (r.adopt ? "yes" : "no") },
    ], c.ab_test),
    h("p", { class: "small muted", style: { marginTop: "6px" } }, "Error on unseen alloys (MAE; balanced accuracy for phase), composition-grouped 5-fold CV repeated 3 times. CALPHAD inputs are used only where error fell in all three repeats."),
    h("h4", { style: { margin: "14px 0 6px" } }, "Check on well-known alloys"),
    table([
      { label: "Alloy", key: "alloy" }, { label: "Reported", key: "reported" },
      { label: "CALPHAD 1000 °C", render: (r) => phaseStr(r.calphad_1000C) }, { label: "CALPHAD 700 °C", render: (r) => phaseStr(r.calphad_700C) },
    ], c.benchmark),
    h("p", { class: "small muted", style: { marginTop: "6px" } }, "Binary data only (no ternary terms): results are approximate. Main weaknesses: two-phase FCC+BCC alloys are usually predicted to contain an intermetallic, and some reported intermetallics are missed."));
}

function phaseStr(s) {
  return (s || "").split(";").filter(Boolean).map((p) => { const [k, v] = p.split(":"); return `${k} ${fmt(100 * Number(v), 0)} %`; }).join(" + ");
}
