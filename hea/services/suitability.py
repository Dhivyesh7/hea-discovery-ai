"""Application-suitability intelligence.

Transparent, rule-based screening. Each application profile lists:
  * quantitative criteria on predicted properties / descriptors (screening thresholds, NOT design allowables),
  * the evidence that mechanical predictions can NOT provide (corrosion, fatigue, creep, oxidation,
    biocompatibility, ...) - these are always reported as missing,
  * the experiments needed before any industrial recommendation.

For a criterion on an ML-predicted property the probability of meeting the threshold is estimated from the
calibrated prediction interval (normal approximation using the 68 % interval half-width on the relevant
side). The fit score is the weighted mean probability; the "evidence coverage" is the share of the
application's decisive requirements that can be assessed at all. Thresholds are configurable heuristics
chosen from typical property levels of incumbent alloy classes and are documented in docs/SUITABILITY.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import erf, sqrt

import numpy as np


@dataclass
class Criterion:
    quantity: str            # property key (ys_T, ...), descriptor key (density_rom, ...) or derived key
    op: str                  # ">=" or "<="
    threshold: float
    weight: float
    why: str


@dataclass
class Application:
    key: str
    name: str
    icon: str
    summary: str
    criteria: list[Criterion]
    missing_evidence: list[str]
    tests: list[str]
    coverage: float          # share of decisive requirements that mechanical/composition data can address
    composition_rules: list = field(default_factory=list)


def _phi(z: float) -> float:
    return 0.5 * (1 + erf(z / sqrt(2)))


NI_CO_CR_V_AL = {"Ni", "Co", "Cr", "V", "Al", "Cu"}
BIO_FRIENDLY = {"Ti", "Zr", "Nb", "Ta", "Mo", "Hf", "Sn"}

APPLICATIONS: list[Application] = [
    Application(
        "aerospace", "Aerospace & structural components", "plane",
        "Load-bearing airframe/engine-cold-section parts need strength with damage tolerance at low weight.",
        [Criterion("ys_T", ">=", 700, 3, "High yield strength for load-bearing parts"),
         Criterion("elongation_T", ">=", 10, 3, "Ductility for damage tolerance and manufacturability"),
         Criterion("specific_ys", ">=", 110, 2, "Specific yield strength (MPa per g/cm³) competitive with Ti/Ni alloys"),
         Criterion("density_rom", "<=", 8.0, 1, "Weight-critical applications")],
        ["Fatigue life (S–N, crack growth)", "Fracture toughness", "Environmental resistance (oxidation/corrosion)",
         "Creep if used above ~0.4 T_m", "Microstructural stability during service"],
        ["Tensile tests to ASTM E8/E8M on wrought material", "High-cycle fatigue (ASTM E466) and crack growth (ASTM E647)",
         "Fracture toughness (ASTM E399 / E1820)", "Microstructure: XRD, SEM/EBSD, TEM", "Density measurement (Archimedes)"],
        0.45),
    Application(
        "automotive", "Automotive applications", "car",
        "Body-in-white, crash and chassis parts value strength–ductility balance, formability and cost.",
        [Criterion("ys_T", ">=", 500, 2, "Strength for crash/structural members"),
         Criterion("elongation_T", ">=", 20, 3, "Formability and crash-energy absorption"),
         Criterion("uts_T", ">=", 800, 1, "Energy absorption capacity"),
         Criterion("density_rom", "<=", 8.0, 1, "Mass reduction"),
         Criterion("hhi_p", "<=", 3000, 1, "Supply concentration of constituent elements (cost/supply-risk proxy)")],
        ["Raw-material cost", "Formability (forming-limit curves)", "Weldability / joining", "High-strain-rate behaviour",
         "Corrosion (with coatings)"],
        ["Tensile and forming-limit tests", "High-strain-rate (crash) testing", "Spot-weld trials", "Cost model of alloying elements"],
        0.45),
    Application(
        "high_temperature", "High-temperature environments", "flame",
        "Turbine/aerospace hot sections and furnace hardware need strength retention at high temperature.",
        [Criterion("tm_mean", ">=", 2000, 2, "High mean melting point (homologous-temperature margin)"),
         Criterion("ys_C_800", ">=", 500, 2, "Predicted compressive yield strength at 800 °C"),
         Criterion("ys_C_1000", ">=", 300, 3, "Predicted compressive yield strength at 1000 °C"),
         Criterion("density_rom", "<=", 10.0, 1, "Rotating parts are density-sensitive")],
        ["Oxidation resistance (often poor for refractory MPEAs - must be measured)", "Creep resistance",
         "Long-term phase stability", "Room-temperature ductility for fabrication", "Thermal-fatigue behaviour"],
        ["Elevated-temperature compression/tension (ASTM E209 / E21)", "Creep tests (ASTM E139)",
         "Isothermal and cyclic oxidation (TGA, furnace exposure)", "Long-term ageing + XRD/SEM phase analysis"],
        0.40),
    Application(
        "wear", "Wear-resistant materials", "gear",
        "Tooling, coatings, bearings and abrasive-wear parts benefit from high hardness.",
        [Criterion("hardness", ">=", 500, 4, "High hardness correlates with abrasive-wear resistance"),
         Criterion("elongation_T", ">=", 2, 1, "Some toughness to resist chipping (low ductility tolerated)")],
        ["Measured wear rate / coefficient of friction", "Fracture toughness for impact-abrasion",
         "Hardness retention at contact temperatures"],
        ["Pin-on-disc / ball-on-disc wear (ASTM G99, G133)", "Dry sand–rubber-wheel abrasion (ASTM G65)",
         "Indentation toughness", "Worn-surface SEM"],
        0.55),
    Application(
        "energy", "Energy & power generation", "bolt",
        "Power-plant, nuclear and hydrogen hardware need strength, ductility and stability over long service.",
        [Criterion("ys_T", ">=", 400, 2, "Structural strength"),
         Criterion("elongation_T", ">=", 15, 2, "Ductility for pressure-retaining parts"),
         Criterion("tm_mean", ">=", 1700, 1, "Thermal margin for elevated service")],
        ["Irradiation tolerance (nuclear)", "Hydrogen embrittlement", "Creep", "Corrosion in coolants/steam",
         "Long-term thermal ageing"],
        ["Tensile + creep tests", "Ion/neutron irradiation studies", "Hydrogen charging + slow-strain-rate tests",
         "Corrosion in service media"],
        0.35,
        composition_rules=[("Co", 0.01, "Contains Co: Co-60 activation is a known concern for nuclear service.")]),
    Application(
        "marine", "Marine applications", "wave",
        "Seawater-exposed structures need corrosion resistance first; mechanical data only cover part of the need.",
        [Criterion("ys_T", ">=", 350, 2, "Structural strength"),
         Criterion("elongation_T", ">=", 20, 2, "Toughness/ductility for impact and fabrication")],
        ["Corrosion in seawater (general, pitting, crevice)", "Stress-corrosion cracking", "Galvanic compatibility",
         "Corrosion fatigue", "Biofouling interaction"],
        ["Potentiodynamic polarisation in 3.5 wt% NaCl", "Salt-spray (ASTM B117)", "Critical pitting temperature (ASTM G150)",
         "SCC testing (slow strain rate)"],
        0.25,
        composition_rules=[("Cr", 0.08, "Contains Cr (a passivating element) - suggestive only; corrosion must be measured.")]),
    Application(
        "cryogenic", "Cryogenic applications", "snow",
        "LNG, hydrogen and space hardware need retained ductility at very low temperature.",
        [Criterion("p_FCC", ">=", 0.6, 3, "FCC alloys generally lack a ductile-to-brittle transition"),
         Criterion("elongation_T", ">=", 30, 2, "High room-temperature ductility as a starting point"),
         Criterion("ys_T", ">=", 300, 1, "Adequate strength")],
        ["Mechanical properties measured at 77 K / 4 K (models predict room temperature only)",
         "Charpy impact energy at cryogenic temperature", "Thermal contraction"],
        ["Tensile tests at 77 K", "Charpy V-notch at 77 K (ASTM E23)", "Fracture toughness at cryogenic temperature"],
        0.35),
    Application(
        "biomedical", "Biomedical applications", "heart",
        "Implants need biocompatibility, corrosion resistance and a low elastic modulus - none predicted here.",
        [Criterion("bio_composition", ">=", 0.8, 3, "Share of the alloy made of elements commonly used in biomedical MPEAs (Ti, Zr, Nb, Ta, Mo, Hf, Sn)"),
         Criterion("ys_T", ">=", 400, 1, "Strength comparable to implant alloys"),
         Criterion("elongation_T", ">=", 10, 1, "Ductility")],
        ["Biocompatibility (ISO 10993)", "Corrosion / ion release in simulated body fluid", "Elastic modulus (stress shielding)",
         "Wear debris behaviour"],
        ["Cytotoxicity and biocompatibility testing (ISO 10993-5)", "Electrochemical corrosion in Hank's/PBS solution",
         "Ion-release measurements (ICP-MS)", "Elastic modulus (nanoindentation / ultrasonic)"],
        0.20,
        composition_rules=[("__bio_flags__", 0.0, "")]),
]


def _quantities(pred: dict, ys_c_hot: dict | None) -> dict:
    q: dict = {}
    for k, p in pred.get("properties", {}).items():
        lo68, hi68 = p["interval68"]
        q[k] = {"value": p["value"], "sd_lo": max(p["value"] - lo68, 1e-9), "sd_hi": max(hi68 - p["value"], 1e-9),
                "source": "prediction", "unit": p["unit"], "trust": p["trust"]["level"]}
    d = {k: v["value"] for k, v in pred.get("descriptors", {}).items()}
    for k in ("density_rom", "tm_mean", "hhi_p", "vec_mean"):
        if k in d:
            q[k] = {"value": d[k], "sd_lo": 0.0, "sd_hi": 0.0, "source": "descriptor"}
    if "ys_T" in q and "density_rom" in q:
        ys = q["ys_T"]
        rho = q["density_rom"]["value"]
        q["specific_ys"] = {"value": ys["value"] / rho, "sd_lo": ys["sd_lo"] / rho, "sd_hi": ys["sd_hi"] / rho, "source": "prediction"}
    if ys_c_hot:
        for t, v in ys_c_hot.items():
            q[f"ys_C_{t}"] = {"value": v["value"], "sd_lo": max(v["value"] - v["interval68"][0], 1e-9),
                              "sd_hi": max(v["interval68"][1] - v["value"], 1e-9), "source": "prediction"}
    ph = pred.get("phase")
    if ph:
        for c, p in zip(ph["classes"], ph["proba"]):
            q[f"p_{c.replace('+', '_').replace('-', '_')}"] = {"value": p, "sd_lo": 0.0, "sd_hi": 0.0, "source": "prediction"}
        q["p_FCC"] = {"value": ph["proba"][ph["classes"].index("FCC")], "sd_lo": 0.0, "sd_hi": 0.0, "source": "prediction"}
    comp = pred.get("composition", {})
    tot = sum(comp.values()) or 1
    q["bio_composition"] = {"value": sum(v for k, v in comp.items() if k in BIO_FRIENDLY) / tot, "sd_lo": 0, "sd_hi": 0,
                            "source": "composition"}
    return q


def _prob(qv: dict, op: str, thr: float) -> float:
    v = qv["value"]
    if op == ">=":
        sd = qv["sd_lo"]
        return float(v >= thr) if sd == 0 else _phi((v - thr) / sd)
    sd = qv["sd_hi"]
    return float(v <= thr) if sd == 0 else _phi((thr - v) / sd)


def _status(p: float) -> str:
    return "met" if p >= 0.8 else "likely" if p >= 0.5 else "uncertain" if p >= 0.2 else "not met"


def assess(pred: dict, ys_c_hot: dict | None = None) -> dict:
    q = _quantities(pred, ys_c_hot)
    comp = pred.get("composition", {})
    apps = []
    for app in APPLICATIONS:
        rows, num, den = [], 0.0, 0.0
        for c in app.criteria:
            if c.quantity not in q:
                rows.append({"quantity": c.quantity, "op": c.op, "threshold": c.threshold, "why": c.why,
                             "status": "not assessable", "probability": None, "value": None})
                continue
            p = _prob(q[c.quantity], c.op, c.threshold)
            num += c.weight * p
            den += c.weight
            rows.append({"quantity": c.quantity, "op": c.op, "threshold": c.threshold, "why": c.why,
                         "value": q[c.quantity]["value"], "probability": p, "status": _status(p),
                         "source": q[c.quantity]["source"]})
        fit = num / den if den else 0.0
        notes = []
        for el, min_frac, msg in app.composition_rules:
            if el == "__bio_flags__":
                flagged = [e for e in comp if e in NI_CO_CR_V_AL and comp[e] >= 1.0]
                if flagged:
                    notes.append("Contains " + ", ".join(flagged) +
                                 " - elements frequently flagged in the biomedical-alloy literature (allergy/ion-release/cytotoxicity concerns). "
                                 "This is a composition screen, not a biocompatibility assessment.")
                    fit *= 0.5
            elif comp.get(el, 0) >= min_frac * 100:
                notes.append(msg)
        low_trust = [r for r in rows if r.get("source") == "prediction" and q.get(r["quantity"], {}).get("trust") == "low"]
        verdict = _verdict(fit, app.coverage)
        apps.append({
            "key": app.key, "name": app.name, "icon": app.icon, "summary": app.summary,
            "fit_score": round(fit, 3), "evidence_coverage": app.coverage, "verdict": verdict,
            "criteria": rows, "supporting": [r for r in rows if r["status"] in ("met", "likely")],
            "limiting": [r for r in rows if r["status"] in ("not met", "uncertain")],
            "missing_evidence": app.missing_evidence, "required_tests": app.tests, "notes": notes,
            "low_trust_inputs": [r["quantity"] for r in low_trust],
        })
    apps.sort(key=lambda a: -a["fit_score"])
    return {"applications": apps, "profile": _profile(q), "advantages": _advantages(q), "risks": _risks(q, pred),
            "disclaimer": ("Screening-level assessment from ML predictions and composition descriptors. It does not establish "
                           "corrosion, fatigue, creep, oxidation or biocompatibility performance, and no alloy here is "
                           "industrially qualified.")}


def _verdict(fit: float, coverage: float) -> str:
    if fit >= 0.7:
        v = "Promising candidate (screening level)"
    elif fit >= 0.45:
        v = "Possible fit with caveats"
    else:
        v = "Unlikely fit on current evidence"
    if coverage < 0.3 and fit >= 0.45:
        v += " - most decisive properties are unassessed"
    return v


def _get(q, k):
    return q[k]["value"] if k in q else None


def _profile(q) -> str:
    hv, ys, el = _get(q, "hardness"), _get(q, "ys_T"), _get(q, "elongation_T")
    parts = []
    if hv is not None:
        parts.append("very hard" if hv >= 600 else "hard" if hv >= 400 else "moderately hard" if hv >= 250 else "soft")
    if el is not None:
        parts.append("brittle-to-limited ductility" if el < 5 else "moderately ductile" if el < 20 else "highly ductile")
    if ys is not None:
        parts.append("high-strength" if ys >= 900 else "medium-strength" if ys >= 450 else "low-strength")
    return ", ".join(parts)


def _advantages(q) -> list[str]:
    out = []
    if (_get(q, "hardness") or 0) >= 500:
        out.append("High predicted hardness - favourable for abrasive wear resistance.")
    if (_get(q, "elongation_T") or 0) >= 25:
        out.append("High predicted tensile ductility - good formability and damage tolerance.")
    if (_get(q, "ys_T") or 0) >= 800:
        out.append("High predicted tensile yield strength.")
    if (_get(q, "tm_mean") or 0) >= 2200:
        out.append("High mean melting point - potential for elevated-temperature strength retention.")
    if (_get(q, "density_rom") or 99) <= 6.5:
        out.append("Low estimated density - attractive specific properties.")
    if (_get(q, "p_FCC") or 0) >= 0.7:
        out.append("Predicted FCC solid solution - typically ductile and tough, including at low temperature.")
    return out


def _risks(q, pred) -> list[str]:
    out = []
    hv, el = _get(q, "hardness"), _get(q, "elongation_T")
    if hv is not None and el is not None and hv >= 500 and el < 5:
        out.append("High hardness with low predicted ductility: suitable for wear surfaces but not for parts that must deform.")
    elif el is not None and el < 5:
        out.append("Low predicted tensile ductility - risk of brittle fracture and difficult fabrication.")
    ph = pred.get("phase")
    if ph and ph["proba"][ph["classes"].index("IM-containing")] >= 0.5:
        out.append("Intermetallic/ordered phases likely - may raise strength but reduce ductility; verify by XRD/SEM.")
    if (_get(q, "density_rom") or 0) >= 11:
        out.append("High estimated density limits weight-critical applications.")
    if (_get(q, "hhi_p") or 0) >= 4000:
        out.append("Constituent elements have highly concentrated global production (supply-risk/cost indicator).")
    od = [k for k, p in pred.get("properties", {}).items() if p["applicability"]["status"] == "out-of-domain"]
    if od:
        out.append("Some predictions are outside the model applicability domain: " + ", ".join(od) + ".")
    return out


def rank_applications(assessment: dict) -> list[tuple[str, float]]:
    return [(a["key"], a["fit_score"]) for a in assessment["applications"]]


__all__ = ["APPLICATIONS", "assess", "rank_applications", "np"]
