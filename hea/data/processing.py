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
