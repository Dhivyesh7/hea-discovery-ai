"""Harmonisation of processing routes and observed phases across sources."""
from __future__ import annotations

import re

PROCESS_CLASSES = ["CAST", "ANNEAL", "WROUGHT", "POWDER", "OTHER"]

_POWDER = {"MA", "BM", "SPS", "PM", "CIP", "HP", "PS", "MM", "HEBM", "PSA", "HTHIPMSA"}
_AM = {"DED", "SLM", "LENS", "AM", "LAAM", "LMD", "EBM", "SHS", "LPBF", "WAAM", "SPRAY", "COATING", "FILM", "SPUTTER", "LC"}
_WROUGHT = {"CR", "HR", "R", "F", "FG", "FORGE", "FORGED", "EX", "EXT", "HPT", "ECAP", "SW", "SWAGE", "WR", "TR", "CW", "HW", "ROLL", "ROLLED", "FSP", "DR"}
_HEAT = {"H", "A", "AT", "HT", "HIP", "RX", "AG", "AGE", "AGED", "SA", "ST", "HOM", "N", "WQ", "AQ", "FC", "Q"}
_CAST = {"AC", "AAM", "VAM", "AIM", "IM", "VIM", "C", "CAST", "AM_ARC", "ARC", "DC", "SC", "LEV", "MS", "BRIDGMAN"}


def classify_processing(raw: str | None) -> str | None:
    """Map a free-text / coded processing route to CAST / ANNEAL / WROUGHT / POWDER / OTHER.

    Precedence follows Borg et al. 2020: powder and additive routes first, then any thermo-mechanical
    working (WROUGHT), then heat treatment of a cast alloy (ANNEAL), else CAST.
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.lower() in {"none", "nan", "na"}:
        return None
    up = s.upper()
    if up in PROCESS_CLASSES:
        return up
    tokens = {t for t in re.split(r"[^A-Z]+", up) if t}
    if tokens & _POWDER:
        return "POWDER"
    if tokens & _AM:
        return "OTHER"
    if tokens & _WROUGHT:
        return "WROUGHT"
    if tokens & _HEAT:
        return "ANNEAL"
    if tokens & _CAST:
        return "CAST"
    return "OTHER"


PHASE_CLASSES = ["FCC", "BCC", "FCC+BCC", "IM-containing"]

_ORDERED = re.compile(r"B2|L12|L1_2|L21|LAVES|C14|C15|C36|SIGMA|MU|SEC|CARBIDE|BORIDE|NITRIDE|OXIDE|D0|HEUSLER|ETA|IM|INTERMETALLIC|CR2B|TION|D2D", re.I)


def classify_phase(raw: str | None) -> str | None:
    """Collapse reported microstructures to four classes.

    FCC            - single FCC solid solution (also FCC+FCC)
    BCC            - single disordered BCC solid solution (also BCC+BCC)
    FCC+BCC        - two disordered solid solutions
    IM-containing  - any ordered/intermetallic/secondary phase reported (B2, L12, Laves, sigma, 'Sec.', ...)
    Returns None for unknown, amorphous, HCP-based or ambiguous ('?') labels.
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.lower() in {"none", "nan", "other", "na"} or "?" in s:
        return None
    up = s.upper().replace(" ", "")
    if "AMORPH" in up or "GLASS" in up or "QUASI" in up:
        return None
    if _ORDERED.search(up):
        return "IM-containing"
    parts = [p for p in up.split("+") if p]
    kinds = set(parts)
    if any(p.startswith("HCP") or p.startswith("BCT") or p.startswith("ORTH") for p in parts):
        return "IM-containing" if len(kinds) > 1 else None
    if kinds == {"FCC"}:
        return "FCC"
    if kinds == {"BCC"}:
        return "BCC"
    if kinds == {"FCC", "BCC"}:
        return "FCC+BCC"
    return None


# =============================================================================== detailed processing history
"""
Detailed processing representation (v2).

Microstructure - and therefore properties - is set by the processing history: how the alloy was made
(melting, powder metallurgy, additive manufacturing), whether it was homogenised, hot/cold worked
(and by how much), annealed/recrystallised (temperature, time), aged, HIP-ed, how it was cooled, and the
resulting grain size. Each record is described by the flags and numbers below. Unknown numeric values
are encoded as -1 with a companion "*_known" flag so tree models can separate "not reported" from zero.
"""
import math as _math

PROC_FLAGS = ["p_melt", "p_powder", "p_am", "p_other", "p_homogenized", "p_hot_worked", "p_cold_worked",
              "p_deformed", "p_annealed", "p_aged", "p_hip", "p_quenched", "p_slow_cooled", "p_detail_known"]
PROC_NUMS = ["p_grain_log10_um", "p_grain_known", "p_cold_reduction_pct", "p_cr_known", "p_anneal_T_C",
             "p_anneal_t_log10_h", "p_anneal_known", "p_hom_T_C", "p_hom_known"]
PROC_FEATURES = PROC_FLAGS + PROC_NUMS

_T_MELT = {"AAM", "VAM", "AIM", "VIM", "IM", "CAST", "DC", "SC", "LEV", "VAC", "RAC", "SUPERGRAVITY", "LM"}
_T_POWDER = {"MA", "BM", "SPS", "CIP", "HP", "PM", "HEBM", "FAST", "HTHIPMSA", "GA", "S"}
_T_AM = {"DED", "LDED", "SLM", "LPBF", "LENS", "AM", "LAAM", "LMD", "EBM", "LC", "LASERCLADDING", "DP", "WAAM"}
_T_HOM = {"H", "HOM"}
_T_HOT = {"HR", "HW", "F", "FORGE", "FORGED", "EX", "HE", "HF"}
_T_COLD = {"CR", "CW", "HPT", "ECAP", "SW", "SWAGE", "CRYO"}
_T_ANN = {"A", "RX", "SA", "ST", "HT"}
_T_AGE = {"AT", "AG", "AGE", "AGED"}
_T_QUENCH = {"WQ", "OQ", "Q", "AQ"}
_T_SLOW = {"FC"}


def _blank() -> dict:
    d = {k: 0.0 for k in PROC_FLAGS}
    d.update({"p_grain_log10_um": -1.0, "p_grain_known": 0.0, "p_cold_reduction_pct": -1.0, "p_cr_known": 0.0,
              "p_anneal_T_C": -1.0, "p_anneal_t_log10_h": -1.0, "p_anneal_known": 0.0, "p_hom_T_C": -1.0, "p_hom_known": 0.0})
    return d


def _num(x):
    try:
        v = float(x)
        return v if _math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def route_features(raw: str | None = None, coarse: str | None = None, grain_size_um=None, cold_reduction_pct=None,
                   anneal_T_C=None, anneal_t_h=None, hom_T_C=None) -> dict:
    """Feature dict from a route code (e.g. 'AAM+H+WQ+CR+A+WQ'), a coarse class, and optional parameters."""
    d = _blank()
    raw = raw if isinstance(raw, str) and raw.strip() else None
    coarse = coarse if isinstance(coarse, str) else None
    toks = [t for t in re.split(r"[^A-Z]+", str(raw).upper()) if t] if raw and str(raw).upper() not in PROCESS_CLASSES else []
    if toks:
        d["p_detail_known"] = 1.0
        first = toks[0]
        s = set(toks)
        if first == "AC" or s & _T_MELT:
            d["p_melt"] = 1.0
        if s & _T_POWDER:
            d["p_powder"] = 1.0
        if s & _T_AM:
            d["p_am"] = 1.0
        if not (d["p_melt"] or d["p_powder"] or d["p_am"]):
            d["p_other"] = 1.0
        d["p_homogenized"] = float(bool(s & _T_HOM))
        d["p_hot_worked"] = float(bool(s & _T_HOT))
        d["p_cold_worked"] = float(bool(s & _T_COLD))
        d["p_annealed"] = float(bool(s & _T_ANN))
        d["p_aged"] = float(bool(s & _T_AGE))
        d["p_hip"] = float("HIP" in s or "HTHIPMSA" in s)
        d["p_quenched"] = float(bool(s & _T_QUENCH))
        d["p_slow_cooled"] = float(bool(s & _T_SLOW))
    else:
        c = (coarse or "").upper()
        if c in ("CAST", "ANNEAL", "WROUGHT"):
            d["p_melt"] = 1.0
        elif c == "POWDER":
            d["p_powder"] = 1.0
        else:
            d["p_other"] = 1.0
        if c == "ANNEAL":
            d["p_annealed"] = 1.0
    d["p_deformed"] = float(d["p_hot_worked"] or d["p_cold_worked"] or (coarse or "").upper() == "WROUGHT")
    gs = _num(grain_size_um)
    if gs and gs > 0:
        d["p_grain_log10_um"], d["p_grain_known"] = _math.log10(gs), 1.0
    cr = _num(cold_reduction_pct)
    if cr is not None and cr >= 0:
        d["p_cold_reduction_pct"], d["p_cr_known"] = cr, 1.0
        if cr > 0:
            d["p_cold_worked"] = d["p_deformed"] = 1.0
    at = _num(anneal_T_C)
    if at is not None and at > 0:
        d["p_anneal_T_C"], d["p_anneal_known"], d["p_annealed"] = at, 1.0, 1.0
        th = _num(anneal_t_h)
        if th and th > 0:
            d["p_anneal_t_log10_h"] = _math.log10(th)
    ht = _num(hom_T_C)
    if ht is not None and ht > 0:
        d["p_hom_T_C"], d["p_hom_known"], d["p_homogenized"] = ht, 1.0, 1.0
    return d


def coarse_from_features(d: dict) -> str:
    if d.get("p_powder"):
        return "POWDER"
    if d.get("p_am") or d.get("p_other"):
        return "OTHER"
    if d.get("p_deformed"):
        return "WROUGHT"
    if d.get("p_annealed") or d.get("p_homogenized") or d.get("p_aged") or d.get("p_hip"):
        return "ANNEAL"
    return "CAST"


PROCESS_PRESETS = {
    "as_cast": {"label": "As-cast (arc/induction melted)", "route": "melt"},
    "homogenized": {"label": "Cast + homogenised", "route": "melt", "homogenized": True, "hom_T_C": 1200, "cooling": "water"},
    "cr_annealed": {"label": "Cast + cold rolled + annealed", "route": "melt", "homogenized": True, "hom_T_C": 1200,
                    "cold_reduction_pct": 70, "annealed": True, "anneal_T_C": 900, "anneal_t_h": 1, "cooling": "water"},
    "cr_only": {"label": "Cast + cold rolled (no anneal)", "route": "melt", "homogenized": True, "cold_reduction_pct": 70},
    "hot_rolled": {"label": "Cast + hot rolled/forged + annealed", "route": "melt", "hot_worked": True, "annealed": True, "anneal_T_C": 1000, "anneal_t_h": 1},
    "aged": {"label": "Cast + homogenised + aged", "route": "melt", "homogenized": True, "aged": True, "cooling": "water"},
    "powder": {"label": "Powder metallurgy (milling + SPS/HIP)", "route": "powder", "hip": True},
    "additive": {"label": "Additive manufacturing (LPBF/DED)", "route": "am"},
}


def user_processing(spec) -> tuple[dict, str, str]:
    """Normalise a user processing spec into (feature dict, coarse class, human label).

    spec may be a coarse class string ('CAST', ...), a preset key ('cr_annealed'), or a dict with keys
    route (melt|powder|am|other), homogenized, hom_T_C, hot_worked, cold_reduction_pct, annealed, anneal_T_C,
    anneal_t_h, aged, hip, cooling (water|oil|air|furnace), grain_size_um, preset.
    """
    if spec is None or spec == "":
        spec = "as_cast"
    if isinstance(spec, str):
        up = spec.upper()
        if up in PROCESS_CLASSES:
            d = route_features(None, up)
            return d, up, {"CAST": "As-cast", "ANNEAL": "Cast + heat treated", "WROUGHT": "Wrought", "POWDER": "Powder metallurgy",
                           "OTHER": "Additive / other"}[up]
        if spec in PROCESS_PRESETS:
            spec = dict(PROCESS_PRESETS[spec])
        else:
            raise ValueError(f"Unknown processing '{spec}'")
    s = dict(spec)
    if s.get("preset") in PROCESS_PRESETS:
        s = {**PROCESS_PRESETS[s["preset"]], **{k: v for k, v in s.items() if k != "preset"}}
    route = s.get("route", "melt")
    toks = {"melt": ["AAM"], "powder": ["MA", "SPS"], "am": ["LPBF"], "other": ["X"]}.get(route, ["X"])
    if s.get("homogenized"):
        toks.append("H")
    if s.get("hot_worked"):
        toks.append("HR")
    cr = _num(s.get("cold_reduction_pct")) or 0
    if cr > 0 or s.get("cold_worked"):
        toks.append("CR")
    if s.get("annealed"):
        toks.append("A")
    if s.get("aged"):
        toks.append("AT")
    if s.get("hip"):
        toks.append("HIP")
    cool = s.get("cooling")
    if cool in ("water", "oil"):
        toks.append("WQ" if cool == "water" else "OQ")
    elif cool == "furnace":
        toks.append("FC")
    code = "+".join(toks)
    d = route_features(code, None, s.get("grain_size_um"), cr if cr > 0 else (0 if s.get("cold_reduction_pct") == 0 else None),
                       s.get("anneal_T_C") if s.get("annealed") else None, s.get("anneal_t_h"), s.get("hom_T_C") if s.get("homogenized") else None)
    if route == "other":
        d["p_melt"] = d["p_powder"] = d["p_am"] = 0.0
        d["p_other"] = 1.0
    coarse = coarse_from_features(d)
    parts = [{"melt": "Melted & cast", "powder": "Powder metallurgy", "am": "Additive manufacturing", "other": "Other route"}.get(route, route)]
    if s.get("homogenized"):
        parts.append("homogenised" + (f" {s['hom_T_C']:g} °C" if _num(s.get("hom_T_C")) else ""))
    if s.get("hot_worked"):
        parts.append("hot worked")
    if cr > 0:
        parts.append(f"cold rolled {cr:g}%")
    if s.get("annealed"):
        parts.append("annealed" + (f" {s['anneal_T_C']:g} °C" if _num(s.get("anneal_T_C")) else "") + (f"/{s['anneal_t_h']:g} h" if _num(s.get("anneal_t_h")) else ""))
    if s.get("aged"):
        parts.append("aged")
    if s.get("hip"):
        parts.append("HIP")
    if cool and cool != "unspecified":
        parts.append(f"{cool} cooled" if cool in ("air", "furnace") else f"{cool} quenched")
    if _num(s.get("grain_size_um")):
        parts.append(f"grain size {s['grain_size_um']:g} µm")
    return d, coarse, ", ".join(parts)
