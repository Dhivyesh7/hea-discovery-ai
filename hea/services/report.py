"""Downloadable alloy report (PDF via ReportLab, charts via Matplotlib)."""
from __future__ import annotations

import io
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,  # noqa: E402
                                TableStyle)

from pathlib import Path  # noqa: E402

from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402

_TTF = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
try:  # DejaVu ships with matplotlib and covers Greek letters / superscripts used in descriptor names
    pdfmetrics.registerFont(TTFont("DejaVu", str(_TTF / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(_TTF / "DejaVuSans-Bold.ttf")))
    FONT, BOLD = "DejaVu", "DejaVu-Bold"
except Exception:  # pragma: no cover
    FONT, BOLD = FONT, BOLD

INK = colors.HexColor("#14213d")
ACCENT = colors.HexColor("#0f766e")
MUTED = colors.HexColor("#5b6475")
LINE = colors.HexColor("#d9dee7")


def _styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("H", parent=s["Heading1"], fontName=BOLD, fontSize=18, textColor=INK, spaceAfter=4))
    s.add(ParagraphStyle("H2x", parent=s["Heading2"], fontName=BOLD, fontSize=12.5, textColor=INK,
                         spaceBefore=10, spaceAfter=4))
    s.add(ParagraphStyle("B", parent=s["BodyText"], fontName=FONT, fontSize=9.5, leading=13, textColor=INK))
    s.add(ParagraphStyle("Sm", parent=s["BodyText"], fontName=FONT, fontSize=8, leading=10.5, textColor=MUTED))
    return s


def _fig(fig) -> Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    w, h = fig.get_size_inches()
    return Image(buf, width=w * 25.4 * mm * 0.95, height=h * 25.4 * mm * 0.95)


def _table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    st = [("FONT", (0, 0), (-1, -1), FONT, 8.5), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
          ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        st += [("FONT", (0, 0), (-1, 0), BOLD, 8.5), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f6"))]
    t.setStyle(TableStyle(st))
    return t


def _prop_chart(props):
    keys = list(props)
    fig, axes = plt.subplots(1, len(keys), figsize=(7.2, 1.9))
    if len(keys) == 1:
        axes = [axes]
    for ax, k in zip(axes, keys):
        p = props[k]
        ax.errorbar([0], [p["value"]], yerr=[[p["value"] - p["interval90"][0]], [p["interval90"][1] - p["value"]]],
                    fmt="o", color="#0f766e", ecolor="#94a3b8", elinewidth=6, capsize=0)
        ax.errorbar([0], [p["value"]], yerr=[[p["value"] - p["interval68"][0]], [p["interval68"][1] - p["value"]]],
                    fmt="o", color="#0f766e", ecolor="#0f766e", elinewidth=6, capsize=0)
        ax.set_xticks([])
        ax.set_title(f"{p['label']}\n[{p['unit']}]", fontsize=7)
        ax.tick_params(labelsize=6.5)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.tight_layout()
    return fig


def _shap_chart(ex, title):
    rows = ex["contributions"][:10][::-1]
    fig, ax = plt.subplots(figsize=(6.8, 2.6))
    vals = [r["shap"] for r in rows]
    ax.barh(range(len(rows)), vals, color=["#0f766e" if v > 0 else "#b45309" for v in vals])
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r["feature"] + (f" = {r['value']:.3g}" if r["value"] is not None else "") for r in rows], fontsize=6.5)
    ax.axvline(0, color="#64748b", lw=0.6)
    ax.set_title(title, fontsize=8)
    ax.tick_params(labelsize=6.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    return fig


def build_pdf(pred: dict, suit: dict | None, metrics: dict | None = None) -> bytes:
    s = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"HEA Discovery AI report - {pred['formula']}")
    E = []
    E.append(Paragraph("HEA DISCOVERY AI", ParagraphStyle("brand", fontName=BOLD, fontSize=8, textColor=ACCENT)))
    E.append(Paragraph(f"Alloy report: {pred['formula']}", s["H"]))
    E.append(Paragraph(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} · processing: {pred.get('processing_label') or pred['processing']} · "
                       f"compression-test temperature: {pred['temperature_C']:g} °C · applicability: <b>{pred['overall_domain']}</b>", s["Sm"]))
    E.append(Spacer(1, 4))
    E.append(Paragraph("<b>Important:</b> values below are machine-learning predictions unless explicitly marked as published "
                       "measurements. They are not experimental results and do not qualify the alloy for any industrial use.", s["B"]))
    comp_rows = [["Element", "at.%"]] + [[k, f"{v:.2f}"] for k, v in sorted(pred["composition"].items(), key=lambda kv: -kv[1])]
    E.append(Paragraph("Composition", s["H2x"]))
    E.append(_table(comp_rows, [30 * mm, 25 * mm]))
    for w in pred.get("warnings", []):
        E.append(Paragraph("⚠ " + w, s["Sm"]))

    E.append(Paragraph("Predicted mechanical properties", s["H2x"]))
    rows = [["Property", "Prediction", "68 % interval", "90 % interval", "Domain", "Trust", "Model"]]
    for k, p in pred["properties"].items():
        rows.append([p["label"], f"{p['value']:.0f} {p['unit']}", f"{p['interval68'][0]:.0f} – {p['interval68'][1]:.0f}",
                     f"{p['interval90'][0]:.0f} – {p['interval90'][1]:.0f}", p["applicability"]["status"], p["trust"]["level"],
                     f"{p['algorithm'].replace('_', ' ')} ({p['model_quality']})"])
    E.append(_table(rows, [38 * mm, 22 * mm, 25 * mm, 25 * mm, 22 * mm, 20 * mm, 30 * mm]))
    if pred["properties"]:
        E.append(_fig(_prop_chart(pred["properties"])))
        E.append(Paragraph("Dark bar: 68 % calibrated interval, light bar: 90 % interval (conformal calibration on alloy-grouped "
                           "cross-validation residuals).", s["Sm"]))
    if pred.get("phase"):
        ph = pred["phase"]
        E.append(Paragraph("Phase prediction", s["H2x"]))
        E.append(_table([["Class"] + ph["classes"], ["Probability"] + [f"{p * 100:.0f}%" for p in ph["proba"]]],
                        [30 * mm] + [30 * mm] * len(ph["classes"])))
    d = pred["descriptors"]
    E.append(Paragraph("Physical descriptors", s["H2x"]))
    keys = ["s_mix", "delta", "h_mix", "omega", "d_chi", "vec_mean", "tm_mean", "density_rom"]
    E.append(_table([["Descriptor", "Value"]] + [[f"{d[k]['label']} {('[' + d[k]['unit'] + ']') if d[k]['unit'] else ''}", (f"{d[k]['value']:,.0f}" if abs(d[k]['value']) >= 100 else f"{d[k]['value']:.3g}")] for k in keys],
                    [80 * mm, 30 * mm]))
    E.append(Paragraph(f"Empirical VEC rule: {pred['empirical_rules']['vec_rule']}.", s["Sm"]))

    if pred.get("explanations"):
        E.append(PageBreak())
        E.append(Paragraph("Explainable AI - what drives each prediction", s["H2x"]))
        for k, ex in pred["explanations"].items():
            lab = pred["properties"][k]["label"] if k in pred["properties"] else k
            E.append(KeepTogether([_fig(_shap_chart(ex, f"{lab}: base {ex['base_value']:.0f} → prediction {ex['prediction']:.0f}"))]))
        E.append(Paragraph("Bars are SHAP contributions (green raises, orange lowers the prediction relative to the average "
                           "training alloy). Method: " + next(iter(pred["explanations"].values()))["method"] + ".", s["Sm"]))

    if suit:
        E.append(PageBreak())
        E.append(Paragraph("Application suitability (screening level)", s["H2x"]))
        E.append(Paragraph(suit["disclaimer"], s["Sm"]))
        rows = [["Application", "Fit", "Evidence coverage", "Verdict"]]
        for a in suit["applications"]:
            rows.append([a["name"], f"{a['fit_score'] * 100:.0f}%", f"{a['evidence_coverage'] * 100:.0f}%", Paragraph(a["verdict"], s["Sm"])])
        E.append(_table(rows, [55 * mm, 15 * mm, 28 * mm, 80 * mm]))
        if suit["advantages"]:
            E.append(Paragraph("Advantages", s["H2x"]))
            for a in suit["advantages"]:
                E.append(Paragraph("• " + a, s["B"]))
        if suit["risks"]:
            E.append(Paragraph("Limitations and risks", s["H2x"]))
            for a in suit["risks"]:
                E.append(Paragraph("• " + a, s["B"]))
        top = suit["applications"][0]
        E.append(Paragraph(f"Before recommending for {top['name'].lower()}", s["H2x"]))
        E.append(Paragraph("Missing evidence: " + "; ".join(top["missing_evidence"]), s["B"]))
        E.append(Paragraph("Required tests: " + "; ".join(top["required_tests"]), s["B"]))

    E.append(Paragraph("Evidence from the literature", s["H2x"]))
    if pred["measured"]:
        rows = [["Property", "Value", "Conditions", "DOI"]]
        for r in pred["measured"][:25]:
            if r["property"] == "phase":
                rows.append(["phase", r["microstructure_raw"] or "", r["processing_raw"] or "", r["doi"]])
            else:
                rows.append([r["property"] + (f" ({r['test_mode']})" if r["test_mode"] else ""), f"{r['value']:.0f} {r['unit']}",
                             f"{r['test_temp_C']:.0f} °C, {r['processing_raw'] or ''}", r["doi"]])
        E.append(Paragraph("This exact composition has published measurements:", s["B"]))
        E.append(_table(rows, [30 * mm, 25 * mm, 55 * mm, 68 * mm]))
    else:
        E.append(Paragraph("No published measurement of this exact composition is in the dataset.", s["B"]))
    rows = [["Nearest measured alloy", "Distance", "Papers", "Example DOI"]]
    for n in pred["similar_alloys"][:5]:
        rows.append([n["formula"], f"{n['distance_atpct']} at.%", str(n["n_papers"]), n["dois"][0] if n["dois"] else ""])
    E.append(_table(rows, [60 * mm, 22 * mm, 16 * mm, 80 * mm]))
    E.append(Spacer(1, 6))
    E.append(Paragraph("Data: Borg et al., Sci. Data 7, 430 (2020), doi:10.1038/s41597-020-00768-9; ULTERA community "
                       "contributions (A.M. Krajewski, Penn State). Elemental data: Magpie (Ward et al. 2016), Miracle radii "
                       "(2010), Takeuchi & Inoue mixing enthalpies (2005).", s["Sm"]))
    doc.build(E)
    return buf.getvalue()
