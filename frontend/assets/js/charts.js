// Dependency-free SVG charts. Every mark that carries data has a data-tip for hover/focus tooltips.
const NS = "http://www.w3.org/2000/svg";
const C = { measured: "#1d232b", predicted: "#2f5e9e", hypothetical: "#6a3f96", violet: "#6a3f96", blue: "#2f5e9e", straw: "#c8a13a", bronze: "#a5612f", rule: "#d5dadf", rule2: "#e6e9ec", muted: "#5e6773", ok: "#2f7d4f", bad: "#b3412f" };
export const COLORS = C;
export const PHASE_COLORS = { FCC: "#2f5e9e", BCC: "#a5612f", "FCC+BCC": "#c8a13a", "IM-containing": "#6a3f96" };

function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) el.setAttribute(k, v);
  kids.flat().forEach((k) => k != null && el.append(k instanceof Node ? k : document.createTextNode(String(k))));
  return el;
}
function svg(w, hgt, label) {
  return s("svg", { class: "chart", viewBox: `0 0 ${w} ${hgt}`, role: "img", "aria-label": label || "chart", preserveAspectRatio: "xMinYMin meet" });
}
export function ticks(lo, hi, n = 5) {
  if (!(hi > lo)) { hi = lo + 1; }
  const span = hi - lo, step0 = span / n, mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((x) => span / x <= n) || 10 * mag;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}
const scale = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);
const f = (v, d = 0) => Number(v).toLocaleString("en-US", { maximumFractionDigits: d });

// global tooltip
let tip;
function showTip(e) {
  const t = e.target.closest("[data-tip]");
  if (!t) { if (tip) tip.style.display = "none"; return; }
  tip ||= Object.assign(document.body.appendChild(document.createElement("div")), { className: "chart-tip" });
  tip.textContent = t.getAttribute("data-tip");
  tip.style.display = "block";
  const x = e.clientX ?? t.getBoundingClientRect().right, y = e.clientY ?? t.getBoundingClientRect().top;
  tip.style.left = Math.min(window.innerWidth - 290, x + 12) + "px";
  tip.style.top = y + 12 + "px";
}
document.addEventListener("mousemove", showTip);
document.addEventListener("focusin", showTip);

// ---------------------------------------------------------------- interval strip (one property)
export function intervalStrip({ value, i68, i90, i95, measured = [], domain, unit }) {
  const W = 520, H = 46, pad = 8;
  const vals = [i95[0], i95[1], value, ...measured];
  let [lo, hi] = domain || [Math.min(...vals), Math.max(...vals)];
  const span = hi - lo || Math.abs(hi) || 1; lo -= span * 0.08; hi += span * 0.08; lo = Math.max(0, lo);
  const x = scale(lo, hi, pad, W - pad);
  const g = svg(W, H, `Prediction ${f(value)} ${unit}, 90% interval ${f(i90[0])} to ${f(i90[1])}`);
  g.append(s("line", { x1: pad, x2: W - pad, y1: 22, y2: 22, stroke: C.rule2, "stroke-width": 1 }));
  g.append(s("rect", { x: x(i95[0]), y: 16, width: Math.max(1, x(i95[1]) - x(i95[0])), height: 12, fill: "#e7eef8", rx: 2, "data-tip": `95% interval ${f(i95[0])}–${f(i95[1])} ${unit}` }));
  g.append(s("rect", { x: x(i90[0]), y: 16, width: Math.max(1, x(i90[1]) - x(i90[0])), height: 12, fill: "#c4d4ea", rx: 2, "data-tip": `90% interval ${f(i90[0])}–${f(i90[1])} ${unit}` }));
  g.append(s("rect", { x: x(i68[0]), y: 16, width: Math.max(1, x(i68[1]) - x(i68[0])), height: 12, fill: "#8fabd3", rx: 2, "data-tip": `68% interval ${f(i68[0])}–${f(i68[1])} ${unit}` }));
  g.append(s("line", { x1: x(value), x2: x(value), y1: 11, y2: 33, stroke: C.predicted, "stroke-width": 3, "data-tip": `Prediction ${f(value)} ${unit}` }));
  measured.forEach((m) => g.append(s("path", { d: `M${x(m)},36 l5,8 h-10 z`, fill: C.measured, "data-tip": `Published measurement ${f(m)} ${unit}`, tabindex: 0 })));
  ticks(lo, hi, 5).forEach((t) => g.append(s("text", { x: x(t), y: 9, "text-anchor": "middle", "font-size": 10 }, f(t))));
  return g;
}

// ---------------------------------------------------------------- scatter (parity / pareto)
export function scatter({ points, xLabel, yLabel, diagonal = false, lines = [], width = 560, height = 400, xDomain, yDomain, errorBars = false }) {
  const m = { l: 58, r: 16, t: 14, b: 44 };
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
  let [x0, x1] = xDomain || [Math.min(...xs), Math.max(...xs)];
  let [y0, y1] = yDomain || [Math.min(...ys), Math.max(...ys)];
  if (diagonal) { x0 = y0 = Math.min(x0, y0); x1 = y1 = Math.max(x1, y1); }
  const px = (x1 - x0) * 0.04 || 1, py = (y1 - y0) * 0.04 || 1;
  x0 -= px; x1 += px; y0 -= py; y1 += py;
  const X = scale(x0, x1, m.l, width - m.r), Y = scale(y0, y1, height - m.b, m.t);
  const g = svg(width, height, `${yLabel} versus ${xLabel}`);
  const gx = s("g", { class: "grid" }), ax = s("g", { class: "axis" });
  ticks(x0, x1, 6).forEach((t) => { gx.append(s("line", { x1: X(t), x2: X(t), y1: m.t, y2: height - m.b })); ax.append(s("text", { x: X(t), y: height - m.b + 16, "text-anchor": "middle" }, f(t, Math.abs(x1 - x0) < 5 ? 1 : 0))); });
  ticks(y0, y1, 6).forEach((t) => { gx.append(s("line", { x1: m.l, x2: width - m.r, y1: Y(t), y2: Y(t) })); ax.append(s("text", { x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" }, f(t, Math.abs(y1 - y0) < 5 ? 1 : 0))); });
  g.append(gx, ax);
  g.append(s("text", { x: (m.l + width - m.r) / 2, y: height - 6, "text-anchor": "middle", class: "lbl" }, xLabel));
  g.append(s("text", { x: 14, y: (m.t + height - m.b) / 2, transform: `rotate(-90 14 ${(m.t + height - m.b) / 2})`, "text-anchor": "middle", class: "lbl" }, yLabel));
  if (diagonal) g.append(s("line", { x1: X(x0), y1: Y(x0), x2: X(x1), y2: Y(x1), stroke: C.muted, "stroke-dasharray": "4 4" }));
  lines.forEach((ln) => {
    const d = ln.points.map((p, i) => `${i ? "L" : "M"}${X(p.x)},${Y(p.y)}`).join("");
    g.append(s("path", { d, fill: "none", stroke: ln.color || C.predicted, "stroke-width": ln.width || 2, "stroke-dasharray": ln.dash || null }));
  });
  points.forEach((p) => {
    if (errorBars && p.lo !== undefined) g.append(s("line", { x1: X(p.x), x2: X(p.x), y1: Y(p.lo), y2: Y(p.hi), stroke: p.color || C.predicted, "stroke-opacity": 0.18 }));
    const attrs = { cx: X(p.x), cy: Y(p.y), r: p.r || 3, fill: p.hollow ? "#fff" : p.color || C.predicted, "fill-opacity": p.opacity ?? 0.75, stroke: p.stroke || (p.hollow ? p.color : "none"), "stroke-width": p.strokeWidth || 1.5, "stroke-dasharray": p.dashed ? "2 2" : null, "data-tip": p.tip || `${f(p.x, 1)}, ${f(p.y, 1)}` };
    if (p.focusable) attrs.tabindex = 0;
    g.append(s("circle", attrs));
    if (p.label) g.append(s("text", { x: X(p.x) + 7, y: Y(p.y) - 6, class: "lbl", "font-size": 11, "font-weight": 600 }, p.label));
  });
  return g;
}

// ---------------------------------------------------------------- horizontal bars
export function hbars({ items, unit = "", width = 560, max, labelWidth = 170, valueFmt = (v) => f(v, 2), signed = false }) {
  const rowH = 24, H = items.length * rowH + 22;
  const g = svg(width, H, "bar chart");
  const vmax = max ?? Math.max(...items.map((i) => Math.abs(i.value)), 1e-9);
  const zero = signed ? labelWidth + (width - labelWidth - 60) / 2 : labelWidth;
  const span = signed ? (width - labelWidth - 60) / 2 : width - labelWidth - 60;
  const X = (v) => zero + (v / vmax) * span;
  if (signed) g.append(s("line", { x1: zero, x2: zero, y1: 4, y2: H - 18, stroke: C.muted }));
  items.forEach((it, i) => {
    const y = 6 + i * rowH;
    g.append(s("text", { x: labelWidth - 8, y: y + 13, "text-anchor": "end", class: "lbl" }, it.label));
    const x0 = Math.min(X(0), X(it.value)), w = Math.max(1, Math.abs(X(it.value) - X(0)));
    g.append(s("rect", { x: x0, y: y + 2, width: w, height: 15, rx: 2, fill: it.color || (it.value >= 0 ? C.predicted : C.bronze), "data-tip": it.tip || `${it.label}: ${valueFmt(it.value)} ${unit}` }));
    const tx = it.value >= 0 ? X(it.value) + 5 : X(it.value) - 5;
    g.append(s("text", { x: tx, y: y + 13, "text-anchor": it.value >= 0 ? "start" : "end" }, valueFmt(it.value)));
  });
  return g;
}

// ---------------------------------------------------------------- grouped vertical bars
export function groupedBars({ groups, series, width = 560, height = 240, yLabel = "", yMax, valueFmt = (v) => f(v, 2) }) {
  // groups: [label]; series: [{name, color, values:[..], dashed}]
  const m = { l: 50, r: 10, t: 16, b: 54 };
  const g = svg(width, height, "grouped bar chart");
  const all = series.flatMap((x) => x.values).filter((v) => v != null);
  const top = yMax ?? Math.max(...all) * 1.1;
  const lo = Math.min(0, ...all);
  const Y = scale(lo, top, height - m.b, m.t);
  ticks(lo, top, 5).forEach((t) => { g.append(s("line", { x1: m.l, x2: width - m.r, y1: Y(t), y2: Y(t), stroke: C.rule2 })); g.append(s("text", { x: m.l - 6, y: Y(t) + 4, "text-anchor": "end" }, valueFmt(t))); });
  const gw = (width - m.l - m.r) / groups.length, bw = Math.min(28, (gw - 12) / series.length);
  groups.forEach((gl, i) => {
    const gx = m.l + i * gw + (gw - bw * series.length) / 2;
    series.forEach((se, j) => {
      const v = se.values[i]; if (v == null) return;
      g.append(s("rect", { x: gx + j * bw, y: Math.min(Y(v), Y(0)), width: bw - 3, height: Math.abs(Y(0) - Y(v)), fill: se.color, rx: 2, "fill-opacity": se.opacity ?? 1, stroke: se.dashed ? se.color : null, "stroke-dasharray": se.dashed ? "3 2" : null, "data-tip": `${gl} · ${se.name}: ${valueFmt(v)}` }));
    });
    const words = String(gl).split(" ");
    const t = s("text", { x: m.l + i * gw + gw / 2, y: height - m.b + 16, "text-anchor": "middle", class: "lbl" });
    words.reduce((lines, w) => { const l = lines[lines.length - 1]; if ((l + " " + w).length > 16 && l) lines.push(w); else lines[lines.length - 1] = (l ? l + " " : "") + w; return lines; }, [""]).forEach((ln, k) => t.append(s("tspan", { x: m.l + i * gw + gw / 2, dy: k ? 13 : 0 }, ln)));
    g.append(t);
  });
  if (yLabel) g.append(s("text", { x: 12, y: (m.t + height - m.b) / 2, transform: `rotate(-90 12 ${(m.t + height - m.b) / 2})`, "text-anchor": "middle", class: "lbl" }, yLabel));
  return g;
}

// ---------------------------------------------------------------- radar
export function radar({ axes, series, size = 360 }) {
  const cx = size / 2, cy = size / 2 + 6, R = size / 2 - 64;
  const g = svg(size, size + 12, "radar chart");
  const ang = (i) => -Math.PI / 2 + (i / axes.length) * 2 * Math.PI;
  [0.25, 0.5, 0.75, 1].forEach((r) => g.append(s("polygon", { points: axes.map((_, i) => `${cx + R * r * Math.cos(ang(i))},${cy + R * r * Math.sin(ang(i))}`).join(" "), fill: "none", stroke: C.rule2 })));
  axes.forEach((a, i) => {
    g.append(s("line", { x1: cx, y1: cy, x2: cx + R * Math.cos(ang(i)), y2: cy + R * Math.sin(ang(i)), stroke: C.rule2 }));
    const lx = cx + (R + 14) * Math.cos(ang(i)), ly = cy + (R + 14) * Math.sin(ang(i));
    g.append(s("text", { x: lx, y: ly + 4, "text-anchor": Math.abs(Math.cos(ang(i))) < 0.2 ? "middle" : Math.cos(ang(i)) > 0 ? "start" : "end", class: "lbl" }, a));
  });
  series.forEach((se) => {
    const pts = se.values.map((v, i) => [cx + R * Math.max(0.02, v ?? 0) * Math.cos(ang(i)), cy + R * Math.max(0.02, v ?? 0) * Math.sin(ang(i))]);
    g.append(s("polygon", { points: pts.map((p) => p.join(",")).join(" "), fill: se.color, "fill-opacity": 0.12, stroke: se.color, "stroke-width": 2, "stroke-dasharray": se.dashed ? "4 3" : null }));
    pts.forEach((p, i) => g.append(s("circle", { cx: p[0], cy: p[1], r: 3.5, fill: se.color, "data-tip": `${se.name} · ${axes[i]}: ${se.raw ? se.raw[i] : f((se.values[i] ?? 0) * 100) + " %"}` })));
  });
  return g;
}

// ---------------------------------------------------------------- histogram
export function histogram({ counts, edges, color = C.predicted, width = 360, height = 150, xLabel = "" }) {
  const m = { l: 34, r: 8, t: 8, b: 32 };
  const g = svg(width, height, `histogram of ${xLabel}`);
  const X = scale(edges[0], edges[edges.length - 1], m.l, width - m.r), Y = scale(0, Math.max(...counts, 1), height - m.b, m.t);
  counts.forEach((c, i) => g.append(s("rect", { x: X(edges[i]) + 0.5, y: Y(c), width: Math.max(0.5, X(edges[i + 1]) - X(edges[i]) - 1), height: height - m.b - Y(c), fill: color, "data-tip": `${f(edges[i])}–${f(edges[i + 1])}: ${c}` })));
  ticks(edges[0], edges[edges.length - 1], 4).forEach((t) => g.append(s("text", { x: X(t), y: height - m.b + 13, "text-anchor": "middle" }, f(t))));
  ticks(0, Math.max(...counts, 1), 3).forEach((t) => g.append(s("text", { x: m.l - 4, y: Y(t) + 4, "text-anchor": "end" }, f(t))));
  if (xLabel) g.append(s("text", { x: (m.l + width - m.r) / 2, y: height - 4, "text-anchor": "middle", class: "lbl" }, xLabel));
  return g;
}

// ---------------------------------------------------------------- SHAP waterfall
export function waterfall({ base, contributions, rest, prediction, unit = "", width = 600 }) {
  const rows = [...contributions];
  if (Math.abs(rest) > 1e-9) rows.push({ feature: "All other factors", shap: rest, value: null });
  const rowH = 24, H = (rows.length + 2) * rowH + 24, lw = 230;
  const g = svg(width, H, "SHAP waterfall");
  let cum = base; const pos = [base];
  rows.forEach((r) => { cum += r.shap; pos.push(cum); });
  const lo = Math.min(...pos), hi = Math.max(...pos), pad = (hi - lo) * 0.12 || 1;
  const X = scale(lo - pad, hi + pad, lw, width - 70);
  const label = (y, t, bold) => g.append(s("text", { x: lw - 8, y: y + 14, "text-anchor": "end", class: "lbl", "font-weight": bold ? 600 : 400 }, t));
  label(4, "Average training alloy", true);
  g.append(s("rect", { x: X(base) - 1, y: 6, width: 2, height: 16, fill: C.muted }));
  g.append(s("text", { x: X(base) + 6, y: 18 }, f(base, 1)));
  let c = base;
  rows.forEach((r, i) => {
    const y = 4 + (i + 1) * rowH;
    const t = r.value !== null && r.value !== undefined ? `${r.feature} = ${f(r.value, 2)}${r.unit ? " " + r.unit : ""}` : r.feature;
    label(y, t.length > 36 ? t.slice(0, 35) + "…" : t);
    const x0 = X(Math.min(c, c + r.shap)), w = Math.max(1.5, Math.abs(X(c + r.shap) - X(c)));
    g.append(s("rect", { x: x0, y: y + 3, width: w, height: 15, rx: 2, fill: r.shap >= 0 ? C.predicted : C.bronze, "data-tip": `${t}: ${r.shap >= 0 ? "+" : ""}${f(r.shap, 1)} ${unit}${r.note ? " — " + r.note : ""}` }));
    g.append(s("text", { x: r.shap >= 0 ? x0 + w + 4 : x0 - 4, y: y + 15, "text-anchor": r.shap >= 0 ? "start" : "end" }, `${r.shap >= 0 ? "+" : "−"}${f(Math.abs(r.shap), 1)}`));
    if (i < rows.length - 1) g.append(s("line", { x1: X(c + r.shap), x2: X(c + r.shap), y1: y + 18, y2: y + rowH + 3, stroke: C.rule }));
    c += r.shap;
  });
  const y = 4 + (rows.length + 1) * rowH;
  label(y, "This alloy (prediction)", true);
  g.append(s("rect", { x: X(prediction) - 1.5, y: y + 2, width: 3, height: 18, fill: C.measured }));
  g.append(s("text", { x: X(prediction) + 7, y: y + 15, "font-weight": 600, class: "lbl" }, `${f(prediction, 1)} ${unit}`));
  return g;
}

// ---------------------------------------------------------------- stacked probability bar
export function probBar({ classes, proba, width = 520 }) {
  const g = svg(width, 44, "phase probabilities");
  let x = 0;
  classes.forEach((c, i) => {
    const w = proba[i] * width;
    g.append(s("rect", { x, y: 0, width: Math.max(0, w - 1), height: 22, fill: PHASE_COLORS[c] || C.muted, "data-tip": `${c}: ${f(proba[i] * 100)}%` }));
    const lab = `${c} ${f(proba[i] * 100)}%`;
    if (w > lab.length * 6.6 + 10) g.append(s("text", { x: x + 6, y: 15, fill: "#fff", style: "fill:#fff", "font-size": 11 }, lab));
    x += w;
  });
  return g;
}

// ---------------------------------------------------------------- confusion matrix
export function confusion({ labels, matrix, width = 420 }) {
  const n = labels.length, cell = (width - 120) / n, H = cell * n + 110;
  const g = svg(width, H, "confusion matrix");
  matrix.forEach((row, i) => {
    const tot = row.reduce((a, b) => a + b, 0) || 1;
    row.forEach((v, j) => {
      const p = v / tot;
      g.append(s("rect", { x: 110 + j * cell, y: 20 + i * cell, width: cell - 2, height: cell - 2, rx: 2, fill: i === j ? C.predicted : C.bronze, "fill-opacity": 0.08 + 0.85 * p, "data-tip": `true ${labels[i]} → predicted ${labels[j]}: ${v} (${f(p * 100)}%)` }));
      g.append(s("text", { x: 110 + j * cell + cell / 2, y: 20 + i * cell + cell / 2 + 4, "text-anchor": "middle", style: p > 0.5 ? "fill:#fff" : "", "font-weight": 600 }, f(p * 100) + "%"));
    });
    g.append(s("text", { x: 104, y: 20 + i * cell + cell / 2 + 4, "text-anchor": "end", class: "lbl" }, labels[i]));
  });
  labels.forEach((l, j) => g.append(s("text", { x: 110 + j * cell + cell / 2, y: 20 + n * cell + 16, "text-anchor": "middle", class: "lbl" }, l)));
  g.append(s("text", { x: 110 + (n * cell) / 2, y: 20 + n * cell + 40, "text-anchor": "middle" }, "Predicted class (rows: reported class)"));
  return g;
}

// ---------------------------------------------------------------- composition bar
export function compBar(comp, colors) {
  const W = 520, g = svg(W, 18, "composition");
  let x = 0;
  Object.entries(comp).sort((a, b) => b[1] - a[1]).forEach(([e, v], i) => {
    const w = (v / 100) * W;
    g.append(s("rect", { x, y: 0, width: Math.max(0, w - 1), height: 18, fill: colors[i % colors.length], "data-tip": `${e}: ${f(v, 1)} at.%` }));
    if (w > 26) g.append(s("text", { x: x + 4, y: 13, style: "fill:#fff", "font-size": 11, "font-weight": 600 }, e));
    x += w;
  });
  return g;
}
