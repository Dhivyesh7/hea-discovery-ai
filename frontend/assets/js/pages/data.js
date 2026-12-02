import { api } from "../api.js";
import { h, fmt, pageHead, panel, loading, table } from "../ui.js";
import { histogram, hbars, groupedBars, COLORS } from "../charts.js";

const PLABEL = { hardness: "Hardness (HV)", ys_T: "Yield strength, tension (MPa)", ys_C: "Yield strength, compression (MPa)", uts_T: "UTS (MPa)", elongation_T: "Elongation, tension (%)", max_strength_C: "Max. compressive strength (MPa)", comp_strain_C: "Compressive strain (%)", phase: "Phase observations" };

export async function render(main) {
  main.append(loading("Loading dataset statistics…"));
  const [st, src] = await Promise.all([api.stats(), api.sources()]);
  main.replaceChildren(pageHead("Dataset & sources", "What the models learned from, where it came from, and what was removed on the way."));
  const props = Object.entries(st.by_property).filter(([k]) => k !== "phase");
  main.append(panel("Coverage by property", "Records after cleaning and de-duplication. Tension and compression results are kept apart.", table([
    { label: "Property", render: ([k]) => PLABEL[k] || k }, { label: "Records", num: true, render: ([, v]) => fmt(v.records) }, { label: "Alloys", num: true, render: ([, v]) => fmt(v.alloys) },
    { label: "Papers", num: true, render: ([, v]) => fmt(v.papers) }, { label: "Range", num: true, render: ([, v]) => (v.min == null ? "–" : `${fmt(v.min)} – ${fmt(v.max)}`) }, { label: "Median", num: true, render: ([, v]) => fmt(v.median) }],
    Object.entries(st.by_property))));
  main.append(panel("Distributions", null, h("div", { class: "grid grid-3" }, props.map(([k, v]) => h("div", {}, h("div", { class: "small", style: { fontWeight: 600 } }, PLABEL[k] || k), histogram({ counts: v.hist, edges: v.edges, color: k.endsWith("_C") ? COLORS.bronze : COLORS.predicted }))))));
  const els = Object.entries(st.element_counts).slice(0, 26).map(([e, n]) => ({ label: e, value: n, color: COLORS.straw }));
  const years = Object.entries(st.years);
  main.append(h("div", { class: "grid grid-2", style: { marginTop: "16px" } },
    panel("Element frequency", "Number of distinct alloys containing each element (> 0.1 at.%).", hbars({ items: els, labelWidth: 40, valueFmt: (x) => fmt(x) })),
    h("div", { class: "stack" },
      panel("Papers per publication year", "MPEA-dataset papers carry years; ULTERA-only papers are counted when the DOI matches.", groupedBars({ groups: years.map(([y]) => y), series: [{ name: "papers", color: COLORS.violet, values: years.map(([, n]) => n) }], height: 200, valueFmt: (x) => fmt(x) })),
      panel("Processing routes and phases", null, h("div", { class: "grid grid-2" },
        table([{ label: "Processing", render: ([k]) => k }, { label: "Records", num: true, render: ([, v]) => fmt(v) }], Object.entries(st.processing)),
        table([{ label: "Phase class", render: ([k]) => k }, { label: "Records", num: true, render: ([, v]) => fmt(v) }], Object.entries(st.phase)))))));
  main.append(panel("Ingested sources", "Only sources with a DOI on every row and an open licence were used.", h("div", { class: "stack" }, src.ingested.map((s) => h("div", { class: "inset" },
    h("b", {}, s.name), h("div", { class: "small" }, s.citation, s.doi ? [" ", h("a", { href: `https://doi.org/${s.doi}`, target: "_blank", rel: "noopener" }, `doi:${s.doi}`)] : ""),
    h("div", { class: "small muted" }, `Licence: ${s.licence}. Fetched from ${s.git_url}. ${s.notes}`))))));
  main.append(panel("Sources evaluated but not ingested", "Listed so that coverage gaps are explicit.", table([
    { label: "Source", render: (s) => h("span", {}, h("b", {}, s.name), h("div", { class: "small muted" }, s.reference)) }, { label: "Status", key: "status" }, { label: "Reason", render: (s) => h("span", { class: "small" }, s.reason) }], src.evaluated_not_ingested)));
  main.append(panel("Cleaning pipeline", `Final: ${fmt(src.summary.n_records)} records, ${fmt(src.summary.n_alloys)} alloys, ${fmt(src.summary.n_dois)} DOIs.`, table([
    { label: "Step", render: (s) => s.step }, { label: "Rows after step", num: true, render: (s) => fmt(s.rows) }, { label: "Removed / note", render: (s) => (s.n_removed != null ? `${fmt(s.n_removed)} duplicates removed` : s.n_rejected != null ? `${s.n_rejected} implausible values rejected` : s.n_unparsable != null ? `${s.n_unparsable} unparsable formula(s)` : s.by_source ? Object.entries(s.by_source).map(([k, v]) => `${k}: ${fmt(v)}`).join(", ") : "") }], src.cleaning_steps),
    src.rejected_examples.length ? h("details", { style: { marginTop: "10px" } }, h("summary", {}, "Rejected values (examples)"), table([{ label: "Alloy", key: "formula_raw" }, { label: "Property", key: "property" }, { label: "Value", num: true, render: (r) => fmt(r.value, 1) }, { label: "DOI", key: "doi" }], src.rejected_examples)) : "",
    h("h3", { style: { marginTop: "14px" } }, "Elemental property data"), h("ul", { class: "small" }, src.element_data.map((c) => h("li", {}, c)))));
}
