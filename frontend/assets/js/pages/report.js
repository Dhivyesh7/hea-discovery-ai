import { api } from "../api.js";
import { h, pageHead, panel, loading, errorBox, store, download, formulaText } from "../ui.js";
import { compositionEditor } from "../ptable.js";
import { DEFAULT_ALLOY, settingsControls, renderResult, processPayload } from "./predictor.js";

export async function render(main) {
  const meta = await api.meta();
  const state = store.get("alloy", structuredClone(DEFAULT_ALLOY));
  const status = h("div");
  const preview = h("div");
  const pdfBtn = h("button", { class: "btn-primary", onClick: pdf }, "Download PDF report");
  const jsonBtn = h("button", { onClick: json }, "Download data (JSON)");
  main.append(pageHead("Alloy report", "A shareable record of one alloy: composition, predictions with intervals, explanations, application screening and the literature evidence."),
    h("div", { class: "split" }, h("div", { class: "stack" },
      panel("Alloy", null, compositionEditor({ meta, state, onChange: () => store.set("alloy", state) })),
      panel("Processing history", null, settingsControls(state, meta),
        h("div", { class: "row", style: { marginTop: "14px" } }, pdfBtn, jsonBtn, h("button", { class: "btn-ghost", onClick: () => window.print() }, "Print preview")), status)),
      preview));
  async function pdf() {
    pdfBtn.disabled = true; status.replaceChildren(loading("Building the PDF (predictions, SHAP charts, suitability)…"));
    try { download(`HEA_report_${formulaText(state.comp)}.pdf`, await api.report({ composition: state.comp, processing: processPayload(state.processing), temperature_C: state.temp })); status.replaceChildren(h("p", { class: "small muted" }, "Report downloaded.")); }
    catch (e) { status.replaceChildren(errorBox(e)); }
    pdfBtn.disabled = false;
  }
  async function json() {
    jsonBtn.disabled = true;
    try { const r = await api.predict({ composition: state.comp, processing: processPayload(state.processing), temperature_C: state.temp, explain: true }); download(`HEA_${formulaText(state.comp)}.json`, JSON.stringify(r.results[0], null, 2)); }
    catch (e) { status.replaceChildren(errorBox(e)); }
    jsonBtn.disabled = false;
  }
  preview.replaceChildren(loading("Preparing preview…"));
  try {
    const r = (await api.predict({ composition: state.comp, processing: processPayload(state.processing), temperature_C: state.temp, explain: true })).results[0];
    preview.replaceChildren(renderResult(r, meta, state));
  } catch (e) { preview.replaceChildren(errorBox(e)); }
}
