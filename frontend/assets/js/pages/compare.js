import { api } from "../api.js";
import { h, fmt, pct, pageHead, panel, loading, errorBox, empty, store, formulaText, domainBadge, download, PROP_ORDER } from "../ui.js";
import { radar, groupedBars, PHASE_COLORS } from "../charts.js";
import { parseFormula } from "../ptable.js";
import { settingsControls, DEFAULT_ALLOY, processPayload } from "./predictor.js";

const SERIES = ["#2f5e9e", "#a5612f", "#6a3f96", "#c8a13a", "#3f7f74", "#9a3b4f"];

export async function render(main) {
  const meta = await api.meta();
  let list = store.get("compare", []);
  if (!list.length) list = [{ comp: { Co: 20, Cr: 20, Fe: 20, Mn: 20, Ni: 20 } }, { comp: { Al: 20, Co: 20, Cr: 20, Fe: 20, Ni: 20 } }, { comp: { Hf: 20, Nb: 20, Ta: 20, Ti: 20, Zr: 20 } }];
  const st = store.get("alloy", structuredClone(DEFAULT_ALLOY));
  const state = { processing: st.processing, temp: st.temp };
  const out = h("div");
  const listBox = h("div", { class: "stack" });
  const input = h("input", { type: "text", placeholder: "Add an alloy by formula, e.g. Al0.3CoCrFeNi", style: { flex: 1 } });
  const add = () => { const c = parseFormula(input.value); if (!c) { input.setCustomValidity("Could not read that formula"); input.reportValidity(); return; } if (list.length >= 6) return; list.push({ comp: c }); input.value = ""; sync(); };
  input.addEventListener("keydown", (e) => e.key === "Enter" && add());
  input.addEventListener("input", () => input.setCustomValidity(""));
  const btn = h("button", { class: "btn-primary", onClick: run }, "Compare");
  function sync() {
    store.set("compare", list);
    listBox.replaceChildren(...list.map((a, i) => h("div", { class: "row" }, h("i", { style: { width: "12px", height: "12px", borderRadius: "2px", background: SERIES[i] } }),
      h("span", { style: { flex: 1, fontWeight: 500 } }, formulaText(a.comp)), h("button", { class: "x", "aria-label": "Remove", onClick: () => { list.splice(i, 1); sync(); } }, "×"))));
  }
  sync();
  main.append(pageHead("Compare alloys", "Put up to six compositions side by side under the same processing assumption."),
    h("div", { class: "split" }, h("div", { class: "stack" }, panel("Alloys", "Add from the predictor or by formula.", listBox, h("div", { class: "row", style: { marginTop: "10px" } }, input, h("button", { onClick: add }, "Add"))),
      panel("Processing history", null, settingsControls(state, meta), h("div", { class: "row", style: { marginTop: "14px" } }, btn))), out));
  async function run() {
    if (list.length < 2) { out.replaceChildren(empty("Add at least two alloys to compare.")); return; }
    btn.disabled = true; out.replaceChildren(loading("Predicting all alloys…"));
    try {
      const res = await api.predict({ compositions: list.map((a) => a.comp), processing: processPayload(state.processing), temperature_C: state.temp });
      out.replaceChildren(view(res.results));
    } catch (e) { out.replaceChildren(errorBox(e)); }
    btn.disabled = false;
  }
  run();
}

function view(results) {
  const props = PROP_ORDER.filter((k) => results[0].properties[k]);
  // normalise for radar using fixed engineering ranges from the dataset scale
  const span = { hardness: [100, 900], ys_T: [100, 1600], uts_T: [300, 2000], elongation_T: [0, 70], ys_C: [100, 2500] };
  const radarSeries = results.map((r, i) => ({ name: formulaText(r.composition), color: SERIES[i], values: props.map((k) => Math.min(1, Math.max(0, (r.properties[k].value - span[k][0]) / (span[k][1] - span[k][0])))), raw: props.map((k) => `${fmt(r.properties[k].value)} ${r.properties[k].unit}`) }));
  const table = h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Property"), results.map((r, i) => h("th", { class: "num", style: { color: SERIES[i] } }, formulaText(r.composition))))),
    h("tbody", {},
      props.map((k) => h("tr", {}, h("td", {}, `${results[0].properties[k].label} (${results[0].properties[k].unit})`), results.map((r) => { const p = r.properties[k]; return h("td", { class: "num" }, h("b", {}, fmt(p.value)), h("div", { class: "small muted" }, `${fmt(p.interval90[0])}–${fmt(p.interval90[1])}`)); }))),
      h("tr", {}, h("td", {}, "Most likely phase"), results.map((r) => h("td", { class: "num" }, r.phase ? `${r.phase.predicted} (${pct(r.phase.confidence)})` : "–"))),
      ["density_rom", "vec_mean", "delta", "h_mix", "tm_mean"].map((k) => h("tr", {}, h("td", {}, `${results[0].descriptors[k].label}${results[0].descriptors[k].unit ? " (" + results[0].descriptors[k].unit + ")" : ""}`), results.map((r) => h("td", { class: "num" }, fmt(r.descriptors[k].value, Math.abs(r.descriptors[k].value) >= 100 ? 0 : 2))))),
      h("tr", {}, h("td", {}, "Data domain"), results.map((r) => h("td", { class: "num" }, domainBadge(r.overall_domain)))),
      h("tr", {}, h("td", {}, "Best application fit"), results.map((r) => h("td", { class: "num small" }, r.suitability ? `${r.suitability.applications[0].name} (${pct(r.suitability.applications[0].fit_score)})` : "–"))),
      h("tr", {}, h("td", {}, "Published records"), results.map((r) => h("td", { class: "num" }, r.measured.length || "none")))));
  const bars = props.map((k) => h("div", {}, h("h3", { style: { fontSize: "1rem", marginBottom: "4px" } }, `${results[0].properties[k].label} (${results[0].properties[k].unit})`),
    groupedBars({ groups: results.map((r) => formulaText(r.composition)), series: [{ name: "prediction", color: "#2f5e9e", values: results.map((r) => r.properties[k].value) }], height: 210, valueFmt: (v) => fmt(v) })));
  return h("div", { class: "stack" },
    panel("Side by side", "Bold: prediction. Below: 90% calibrated interval.", h("div", { class: "table-wrap" }, table),
      h("div", { class: "row", style: { marginTop: "10px" } }, h("button", { onClick: () => download("hea_comparison.json", JSON.stringify(results, null, 2)) }, "Download comparison (JSON)"),
        h("button", { onClick: () => download("hea_comparison.csv", toCSV(results, props), "text/csv") }, "Download comparison (CSV)"))),
    h("div", { class: "grid grid-2" },
      panel("Property profile", "Each axis scaled to a typical HEA range (hardness 100–900 HV, tensile YS 100–1600 MPa, UTS 300–2000 MPa, elongation 0–70 %, compressive YS 100–2500 MPa).", radar({ axes: props.map((k) => results[0].properties[k].label.replace(" (tension)", " T").replace(" (compression)", " C")), series: radarSeries }),
        h("div", { class: "legend-row" }, radarSeries.map((s) => h("span", {}, h("i", { style: { background: s.color } }), s.name)))),
      panel("Phase probabilities", null, h("div", { class: "stack" }, results.map((r, i) => h("div", {}, h("div", { class: "small", style: { color: SERIES[i], fontWeight: 600 } }, formulaText(r.composition)),
        h("div", { class: "comp-bar" }, r.phase.classes.map((c, j) => h("span", { title: `${c}: ${pct(r.phase.proba[j])}`, style: { width: pct(r.phase.proba[j], 2), background: PHASE_COLORS[c] } })))))),
        h("div", { class: "legend-row", style: { marginTop: "10px" } }, Object.entries(PHASE_COLORS).map(([c, col]) => h("span", {}, h("i", { style: { background: col } }), c))))),
    panel("Property by property", null, h("div", { class: "grid grid-2" }, bars)));
}

function toCSV(results, props) {
  const head = ["alloy", ...props.flatMap((k) => [k, `${k}_lo90`, `${k}_hi90`]), "phase", "domain"];
  const rows = results.map((r) => [formulaText(r.composition), ...props.flatMap((k) => [r.properties[k].value, ...r.properties[k].interval90].map((v) => v.toFixed(1))), r.phase?.predicted || "", r.overall_domain]);
  return [head, ...rows].map((x) => x.join(",")).join("\n");
}
