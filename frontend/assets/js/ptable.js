// Interactive periodic table + composition editor components.
import { h, fmt, ELEMENT_COLORS } from "./ui.js";
import { compBar } from "./charts.js";

const HEAT = ["#f7f1df", "#efe0b0", "#e6cf8a", "#d6b55a", "#c8a13a", "#b7803a", "#a5612f", "#874e5e", "#6a3f96", "#4c4f9b", "#2f5e9e"];

export function periodicTable({ elements, selected = new Set(), onToggle, heat = null, compact = false, training = null, intro = false, label = "Periodic table" }) {
  const grid = h("div", { class: `ptable${compact ? " compact" : ""}${heat ? " heat" : ""}${intro ? " intro" : ""}`, role: "group", "aria-label": label });
  const byPos = new Map(elements.map((e) => [`${e.row}-${e.col}`, e]));
  const maxHeat = heat ? Math.max(...Object.values(heat), 1) : 1;
  const draw = () => {
    grid.innerHTML = "";
    for (let r = 1; r <= 9; r++) {
      if (r === 8) grid.append(h("div", { class: "gap", "aria-hidden": "true" }));
      for (let c = 1; c <= 18; c++) {
        const e = byPos.get(`${r}-${c}`);
        if (!e) { grid.append(h("div", { "aria-hidden": "true" })); continue; }
        const n = heat ? heat[e.symbol] || 0 : 0;
        const style = { "--z": e.Z };
        if (heat && e.supported) {
          const idx = n ? Math.min(HEAT.length - 1, Math.round((Math.log1p(n) / Math.log1p(maxHeat)) * (HEAT.length - 1))) : 0;
          style.background = n ? HEAT[idx] : "#fff";
          if (idx >= 7) style.color = "#fff";
        }
        const unseen = training && e.supported && !training.has(e.symbol);
        const tip = `${e.symbol} (Z=${e.Z})` + (e.supported ? (heat ? ` — in ${n} measured alloys` : "") + (unseen ? " — not present in training data" : "") : " — no descriptor data");
        const b = h("button", { class: `el${selected.has(e.symbol) ? " sel" : ""}${unseen ? " unseen" : ""}`, style, disabled: !e.supported || null,
          title: tip, "aria-label": tip, "aria-pressed": selected.has(e.symbol) ? "true" : "false",
          onClick: () => { onToggle && onToggle(e.symbol); } }, h("small", {}, e.Z), e.symbol);
        grid.append(b);
      }
    }
  };
  draw();
  grid.redraw = (sel) => { selected = sel || selected; draw(); };
  return grid;
}

// Composition editor bound to a state object {comp: {El: at.%}}.
export function compositionEditor({ meta, state, onChange, maxElements = 10 }) {
  const wrap = h("div", { class: "stack" });
  const training = new Set(meta.training_elements);
  const pt = periodicTable({ elements: meta.elements, selected: new Set(Object.keys(state.comp)), compact: true, training,
    label: "Choose elements", onToggle: (sym) => {
      if (state.comp[sym] !== undefined) delete state.comp[sym];
      else if (Object.keys(state.comp).length < maxElements) state.comp[sym] = 0;
      if (Object.keys(state.comp).length && Object.values(state.comp).every((v) => v === 0)) equimolar();
      else rebalanceNew(sym);
      sync();
    } });
  const formulaIn = h("input", { type: "text", placeholder: "or type a formula, e.g. Al0.5CoCrFeNi or Ti30Zr30Hf16Nb24", "aria-label": "Formula", style: { width: "100%" } });
  const parseBtn = h("button", { onClick: () => { const c = parseFormula(formulaIn.value); if (c) { state.comp = c; sync(); } else formulaIn.setCustomValidity("Could not read that formula"), formulaIn.reportValidity(); } }, "Use formula");
  formulaIn.addEventListener("input", () => formulaIn.setCustomValidity(""));
  formulaIn.addEventListener("keydown", (e) => { if (e.key === "Enter") parseBtn.click(); });
  const rows = h("div", { class: "comp-rows" });
  const bar = h("div");
  const sumNote = h("div", { class: "small muted" });
  const tools = h("div", { class: "row" },
    h("button", { onClick: () => { equimolar(); sync(); } }, "Make equimolar"),
    h("button", { onClick: () => { normalize(); sync(); } }, "Normalise to 100%"),
    h("button", { class: "btn-ghost", onClick: () => { state.comp = {}; sync(); } }, "Clear"));

  function equimolar() { const k = Object.keys(state.comp); k.forEach((e) => (state.comp[e] = +(100 / k.length).toFixed(2))); }
  function normalize() { const t = Object.values(state.comp).reduce((a, b) => a + b, 0); if (t > 0) Object.keys(state.comp).forEach((e) => (state.comp[e] = +((state.comp[e] / t) * 100).toFixed(2))); }
  function rebalanceNew(sym) {
    if (state.comp[sym] === 0) { const k = Object.keys(state.comp).length; state.comp[sym] = +(100 / k).toFixed(2); normalize(); }
  }
  function sync() {
    pt.redraw(new Set(Object.keys(state.comp)));
    rows.innerHTML = "";
    Object.entries(state.comp).forEach(([e, v]) => {
      const num = h("input", { type: "number", min: 0, max: 100, step: 0.5, value: v, "aria-label": `${e} at.%` });
      const rng = h("input", { type: "range", min: 0, max: 60, step: 0.5, value: v, "aria-label": `${e} slider` });
      const set = (x) => { state.comp[e] = Math.max(0, +x || 0); num.value = state.comp[e]; rng.value = state.comp[e]; drawBar(); onChange && onChange(state.comp); };
      num.addEventListener("change", () => set(num.value));
      rng.addEventListener("input", () => set(rng.value));
      rows.append(h("div", { class: "comp-row" }, h("span", { class: "sym", title: training.has(e) ? "" : "Not in training data" }, e, training.has(e) ? "" : "*"),
        rng, num, h("button", { class: "x", "aria-label": `Remove ${e}`, onClick: () => { delete state.comp[e]; sync(); } }, "×")));
    });
    drawBar();
    onChange && onChange(state.comp);
  }
  function drawBar() {
    bar.innerHTML = "";
    const t = Object.values(state.comp).reduce((a, b) => a + b, 0);
    if (t > 0) {
      const n = Object.fromEntries(Object.entries(state.comp).map(([e, v]) => [e, (v / t) * 100]));
      bar.append(compBar(n, ELEMENT_COLORS));
    }
    sumNote.textContent = Object.keys(state.comp).length ? `Total ${fmt(t, 2)} at.%` + (Math.abs(t - 100) > 0.05 ? " — amounts are normalised to 100% when predicting." : "") : "Pick 2–10 elements on the table, or type a formula.";
    const unseen = Object.keys(state.comp).filter((e) => !training.has(e));
    if (unseen.length) sumNote.textContent += ` * ${unseen.join(", ")} not present in the training data.`;
  }
  wrap.append(pt, h("div", { class: "row" }, h("div", { style: { flex: 1 } }, formulaIn), parseBtn), rows, bar, sumNote, tools);
  sync();
  return wrap;
}

export function parseFormula(str) {
  const s = (str || "").replace(/[_{}\s]/g, "");
  if (!s) return null;
  const re = /([A-Z][a-z]?)(\d*\.?\d*)/g;
  let m, out = {}, consumed = 0;
  while ((m = re.exec(s))) { if (m.index !== consumed) return null; consumed = re.lastIndex; const v = m[2] === "" ? 1 : parseFloat(m[2]); out[m[1]] = (out[m[1]] || 0) + v; }
  if (consumed !== s.length || !Object.keys(out).length) return null;
  const t = Object.values(out).reduce((a, b) => a + b, 0);
  return Object.fromEntries(Object.entries(out).map(([e, v]) => [e, +((v / t) * 100).toFixed(2)]));
}

export { HEAT };
