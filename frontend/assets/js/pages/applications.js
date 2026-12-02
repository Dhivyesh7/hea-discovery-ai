import { api } from "../api.js";
import { h, fmt, pct, pageHead, panel, loading, errorBox, store, formulaNode, domainBadge } from "../ui.js";
import { compositionEditor } from "../ptable.js";
import { DEFAULT_ALLOY, settingsControls, processPayload } from "./predictor.js";

const QLABEL = { ys_T: "Yield strength (tension)", uts_T: "UTS", elongation_T: "Elongation", hardness: "Hardness", density_rom: "Estimated density", tm_mean: "Mean melting point",
  specific_ys: "Specific yield strength", ys_C_800: "Compressive YS at 800 °C", ys_C_1000: "Compressive YS at 1000 °C", hhi_p: "Supply concentration (HHI)", p_FCC: "Probability of FCC", bio_composition: "Biomedical-element share" };
const QUNIT = { ys_T: "MPa", uts_T: "MPa", elongation_T: "%", hardness: "HV", density_rom: "g/cm³", tm_mean: "K", specific_ys: "MPa·cm³/g", ys_C_800: "MPa", ys_C_1000: "MPa", hhi_p: "", p_FCC: "", bio_composition: "" };

export async function render(main) {
  const meta = await api.meta();
  const state = store.get("alloy", structuredClone(DEFAULT_ALLOY));
  const out = h("div");
  const btn = h("button", { class: "btn-primary", onClick: run }, "Assess applications");
  main.append(pageHead("Application suitability", "A transparent screening of where the alloy could be useful, what supports it, what rules it out and which tests are still missing."),
    h("div", { class: "split" }, h("div", { class: "stack" }, panel("Alloy", null, compositionEditor({ meta, state, onChange: () => store.set("alloy", state) })),
      panel("Processing history", null, settingsControls(state, meta), h("div", { class: "row", style: { marginTop: "14px" } }, btn))), out));
  async function run() {
    btn.disabled = true; out.replaceChildren(loading("Predicting properties and scoring applications…"));
    try {
      const r = (await api.predict({ composition: state.comp, processing: processPayload(state.processing), temperature_C: state.temp })).results[0];
      store.set("alloy", state);
      out.replaceChildren(renderSuitability(r));
    } catch (e) { out.replaceChildren(errorBox(e)); }
    btn.disabled = false;
  }
  if (Object.keys(state.comp).length >= 2) run();
}

export function renderSuitability(r) {
  const s = r.suitability;
  const wrap = h("div", { class: "stack" });
  wrap.append(panel(null, null, h("div", { class: "result-head" }, h("div", {}, formulaNode(r.composition),
    h("p", { class: "muted", style: { margin: "4px 0 0" } }, s.profile ? `Profile: ${s.profile}.` : "")), domainBadge(r.overall_domain)),
    h("div", { class: "callout", style: { marginTop: "10px" } }, s.disclaimer)));
  const good = s.applications.filter((a) => a.fit_score >= 0.45), poor = s.applications.filter((a) => a.fit_score < 0.45);
  const card = (a, i) => {
    const d = h("details", { class: `app-card${i === 0 && a.fit_score >= 0.45 ? " top" : ""}`, open: i === 0 || null });
    d.append(h("summary", {}, h("div", { class: "app-line" },
      h("div", {}, h("h3", {}, a.name), h("div", { class: "small muted" }, a.verdict)),
      h("div", { title: "Weighted probability that the screening criteria are met" }, h("div", { class: "small muted" }, `Fit ${pct(a.fit_score)}`), h("div", { class: "meter" }, h("span", { style: { width: pct(a.fit_score) } }))),
      h("div", { title: "Share of the decisive requirements that predictions can address at all" }, h("div", { class: "small muted" }, `Evidence coverage ${pct(a.evidence_coverage)}`), h("div", { class: "meter" }, h("span", { style: { width: pct(a.evidence_coverage), background: "var(--straw)" } }))))));
    const crit = h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Requirement"), h("th", { class: "num" }, "Predicted"), h("th", {}, "Threshold"), h("th", {}, "Status"), h("th", {}, "Why it matters"))),
      h("tbody", {}, a.criteria.map((c) => h("tr", {}, h("td", {}, QLABEL[c.quantity] || c.quantity),
        h("td", { class: "num" }, c.value == null ? "–" : `${fmt(c.value, c.value < 2 ? 2 : 0)} ${QUNIT[c.quantity] || ""}`),
        h("td", {}, `${c.op} ${fmt(c.threshold, c.threshold < 2 ? 2 : 0)} ${QUNIT[c.quantity] || ""}`),
        h("td", {}, h("span", { class: `chip ${(c.status || "").replace(" ", "-")}` }, c.status), c.probability != null ? h("span", { class: "small muted" }, ` ${pct(c.probability)}`) : ""),
        h("td", { class: "small" }, c.why)))));
    d.append(h("div", { style: { marginTop: "12px" } }, h("div", { class: "table-wrap" }, crit),
      a.notes.length ? h("div", { class: "callout", style: { marginTop: "10px" } }, a.notes.map((n) => h("div", {}, n))) : "",
      a.low_trust_inputs.length ? h("p", { class: "small muted" }, `Low-confidence inputs: ${a.low_trust_inputs.map((q) => QLABEL[q] || q).join(", ")}.`) : "",
      h("div", { class: "grid grid-2", style: { marginTop: "12px" } },
        h("div", { class: "inset" }, h("b", {}, "Evidence these predictions cannot provide"), h("ul", {}, a.missing_evidence.map((m) => h("li", {}, m)))),
        h("div", { class: "inset" }, h("b", {}, "Tests before any industrial recommendation"), h("ul", {}, a.required_tests.map((m) => h("li", {}, m)))))));
    return d;
  };
  wrap.append(panel("Potential applications", "Ranked by fit score. Open a row for the criteria, missing evidence and required experiments.", h("div", { class: "stack" }, good.length ? good.map(card) : h("p", { class: "muted" }, "No application reaches the screening threshold on current predictions."))));
  wrap.append(h("div", { class: "grid grid-2" },
    panel("Advantages", null, s.advantages.length ? h("ul", {}, s.advantages.map((a) => h("li", {}, a))) : h("p", { class: "muted" }, "No standout advantage from the predicted properties.")),
    panel("Limitations and risks", null, s.risks.length ? h("ul", {}, s.risks.map((a) => h("li", {}, a))) : h("p", { class: "muted" }, "No specific risk flagged beyond the general missing evidence."))));
  if (poor.length) wrap.append(panel("Where it is unlikely to fit", "Applications whose screening criteria are mostly not met.", h("div", { class: "stack" }, poor.map((a) => card(a, 99)))));
  if (r.hot_strength && Object.keys(r.hot_strength).length) {
    wrap.append(panel("Elevated-temperature compressive strength (predicted)", "Used by the high-temperature screen. Compression data only; tensile behaviour at temperature is not modelled.",
      h("div", { class: "kv" }, Object.entries(r.hot_strength).map(([t, v]) => h("div", {}, h("b", {}, `${fmt(v.value)} MPa`), h("span", {}, `at ${t} °C · 90%: ${fmt(v.interval90[0])}–${fmt(v.interval90[1])} · ${v.applicability.status}`))))));
  }
  return wrap;
}
