import { api } from "../api.js";
import { h, fmt, panel, loading, store, table } from "../ui.js";
import { periodicTable } from "../ptable.js";

export async function render(main) {
  main.append(loading("Loading dataset overview…"));
  const [meta, stats] = await Promise.all([api.meta(), api.stats()]);
  main.replaceChildren();
  const picked = new Set();
  const detail = h("div", { class: "el-detail small muted" }, "Select elements to build an alloy; the shading shows how many measured alloys contain each element.");
  const go = h("button", { class: "btn-primary", disabled: true, onClick: () => {
    const comp = Object.fromEntries([...picked].map((e) => [e, +(100 / picked.size).toFixed(2)]));
    store.set("alloy", { comp, processing: "CAST", temp: 25 }); location.hash = "#/predict"; } }, "Predict this alloy");
  const lit = h("button", { disabled: true, onClick: () => { location.hash = `#/literature?elements=${[...picked].join(",")}`; } }, "Find papers with these elements");
  const pt = periodicTable({ elements: meta.elements, heat: stats.element_counts, intro: true, label: "Elements by data coverage", onToggle: (s) => {
    picked.has(s) ? picked.delete(s) : picked.add(s); pt.redraw(picked);
    go.disabled = picked.size < 2; lit.disabled = picked.size < 1;
    detail.textContent = picked.size ? `${[...picked].join("–")}: equimolar ${picked.size}-element alloy. ${[...picked].map((e) => `${e} appears in ${stats.element_counts[e] || 0} measured alloys`).join("; ")}.` : "Select elements to build an alloy.";
  } });
  const facts = h("div", { class: "facts" },
    [[stats.n_records, "curated measurements"], [stats.n_alloys, "distinct alloys"], [stats.n_papers, "source papers (DOIs)"], [stats.n_systems, "alloy systems"]].map(([v, l]) => h("div", {}, h("b", {}, fmt(v)), h("span", {}, l))));
  main.append(h("section", { class: "hero" },
    h("div", { class: "hero-intro" },
      h("h1", {}, "From trial-and-error alloying to data-driven discovery"),
      h("div", {}, h("p", {}, "HEA Discovery AI learns from published experiments on multi-principal-element alloys. Predict properties with honest uncertainty, check where an alloy could be used, design new compositions and choose the next experiment."))),
    facts,
    panel(null, null, h("div", { class: "panel-head" }, h("div", {}, h("h2", {}, "Where the experimental data are"), h("p", {}, "Element shading = number of measured alloys containing it. Greyed elements lack descriptor data.")),
      h("div", { class: "heat-legend" }, "fewer", h("span", { class: "bar" }), "more")), pt, h("div", { class: "row", style: { marginTop: "12px" } }, detail, h("span", { class: "spacer" }), lit, go))));

  const t = meta.targets;
  const rel = table([
    { label: "Prediction", render: (x) => h("a", { href: "#/models" }, x.label) },
    { label: "Training data", render: (x) => (x.n_records ? `${fmt(x.n_records)} records, ${fmt(x.n_alloys)} alloys` : "–") },
    { label: "Selected model", render: (x) => (x.algorithm || "–").replaceAll("_", " ") },
    { label: "Accuracy on unseen alloys", render: (x) => (x.kind === "classification" ? `balanced accuracy ${fmt(x.balanced_accuracy, 2)}` : `R² ${fmt(x.r2, 2)}, MAE ${fmt(x.mae)} ${x.unit}`) },
  ], t.filter((x) => x.available));
  main.append(h("div", { class: "grid grid-2", style: { marginTop: "16px" } },
    panel("How reliable are the models?", "Scores from nested cross-validation where every test alloy is absent from training — the honest measure for new alloys.", rel,
      h("p", { class: "small muted", style: { marginTop: "10px" } }, "Hardness and compressive strength are predicted well; tensile strength and especially elongation depend on processing details the data do not capture, so their intervals are wide.")),
    panel("Start here", null, h("div", { class: "quick" },
      [["#/predict", "Predict an alloy", "Properties, intervals, SHAP and evidence"], ["#/design", "Design to a specification", "Set targets, get ranked candidates"], ["#/experiment", "Plan the next experiment", "Uncertainty-aware suggestions"],
        ["#/applications", "Check applications", "Screening with missing-evidence list"], ["#/literature", "Explore the literature", `${fmt(stats.n_papers)} papers with DOIs`], ["#/data", "Inspect the data", "Sources, cleaning and coverage"]]
        .map(([href, title, sub]) => h("a", { href }, h("b", {}, title), h("span", {}, sub)))))));
  main.append(panel("Most-studied alloy systems", "Number of distinct compositions per element set.", table([
    { label: "System", render: (r) => h("a", { href: `#/literature?elements=${r[0].replaceAll("-", ",")}&mode=exact` }, r[0]) },
    { label: "Alloys", num: true, render: (r) => r[1] }], Object.entries(stats.top_systems).slice(0, 10))));
}
