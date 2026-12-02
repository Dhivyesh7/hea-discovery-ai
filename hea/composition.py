"""Composition parsing, validation and normalisation.

Accepts the notations found in HEA literature and databases, e.g.
    "AlCoCrFeNi", "Al0.5CoCrFeNi", "Ti30 Zr30 Hf16 Nb24", "Zr Nb Ta Hf0.2",
    "(FeCoNi)86Al7Ti7", "Al_{0.3}CoCrFeNi", dicts {"Al": 10, "Co": 22.5, ...}
and returns atomic fractions summing to 1.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import lru_cache
from typing import Mapping

from .elements import ELEMENTS

_TOKEN = re.compile(r"([A-Z][a-z]?)|(\()|(\))|(\d*\.?\d+(?:[eE][-+]?\d+)?)")


class CompositionError(ValueError):
    pass


def _clean(formula: str) -> str:
    s = formula.strip()
    s = s.replace("_", "").replace("{", "").replace("}", "").replace("[", "(").replace("]", ")")
    s = re.sub(r"\s+", "", s)
    return s


def _parse(tokens: list[tuple[str, str]], i: int = 0) -> tuple[dict[str, float], int]:
    out: dict[str, float] = defaultdict(float)
    while i < len(tokens):
        kind, val = tokens[i]
        if kind == "el":
            amt = 1.0
            if i + 1 < len(tokens) and tokens[i + 1][0] == "num":
                amt = float(tokens[i + 1][1])
                i += 1
            out[val] += amt
            i += 1
        elif kind == "(":
            sub, i = _parse(tokens, i + 1)
            mult = 1.0
            if i < len(tokens) and tokens[i][0] == "num":
                mult = float(tokens[i][1])
                i += 1
            tot = sum(sub.values())
            for k, v in sub.items():  # a group multiplier is applied to the normalised group
                out[k] += mult * v / tot if tot > 0 else 0.0
        elif kind == ")":
            return out, i + 1
        else:  # stray number
            raise CompositionError(f"Unexpected number '{val}' in formula")
    return out, i


@lru_cache(maxsize=20000)
def _parse_formula_cached(formula: str) -> tuple[tuple[str, float], ...]:
    s = _clean(formula)
    if not s:
        raise CompositionError("Empty composition")
    pos = 0
    tokens: list[tuple[str, str]] = []
    for m in _TOKEN.finditer(s):
        if m.start() != pos:
            raise CompositionError(f"Cannot parse '{s[pos:m.start()]}' in '{formula}'")
        pos = m.end()
        if m.group(1):
            tokens.append(("el", m.group(1)))
        elif m.group(2):
            tokens.append(("(", "("))
        elif m.group(3):
            tokens.append((")", ")"))
        else:
            tokens.append(("num", m.group(4)))
    if pos != len(s):
        raise CompositionError(f"Cannot parse '{s[pos:]}' in '{formula}'")
    raw, _ = _parse(tokens)
    return tuple(sorted(raw.items()))


def parse_formula(formula: str) -> dict[str, float]:
    """Parse a formula string into raw (un-normalised) amounts."""
    return dict(_parse_formula_cached(formula))


def normalize(comp: Mapping[str, float] | str, *, strict: bool = True) -> dict[str, float]:
    """Return atomic fractions (sum = 1) with elements sorted alphabetically.

    strict=True raises for unknown element symbols or non-positive totals.
    """
    raw = parse_formula(comp) if isinstance(comp, str) else dict(comp)
    clean: dict[str, float] = {}
    for el, amt in raw.items():
        el = el.strip()
        if el not in ELEMENTS:
            if strict:
                raise CompositionError(f"Unknown element symbol '{el}'")
            continue
        a = float(amt)
        if a < 0:
            raise CompositionError(f"Negative amount for {el}")
        if a > 0:
            clean[el] = clean.get(el, 0.0) + a
    tot = sum(clean.values())
    if tot <= 0:
        raise CompositionError("Composition has no positive amounts")
    return {k: clean[k] / tot for k in sorted(clean)}


def comp_key(fracs: Mapping[str, float], step: float = 0.005) -> str:
    """Canonical key used for duplicate detection and grouped CV (fractions rounded to 0.5 at.%)."""
    parts = []
    for el in sorted(fracs):
        v = round(fracs[el] / step) * step
        if v > 0:
            parts.append(f"{el}{v * 100:.1f}")
    return "-".join(parts)


def system_key(fracs: Mapping[str, float], min_frac: float = 0.0) -> str:
    """Alloy system (set of elements), e.g. 'Al-Co-Cr-Fe-Ni'."""
    return "-".join(sorted(el for el, v in fracs.items() if v > min_frac))


def pretty(fracs: Mapping[str, float], digits: int = 1) -> str:
    """Human readable at.% formula, e.g. Al10.0Co22.5Cr22.5Fe22.5Ni22.5"""
    order = sorted(fracs, key=lambda e: (-fracs[e], e))
    return "".join(f"{el}{fracs[el] * 100:.{digits}f}" for el in order)


def validate_user_composition(comp: Mapping[str, float] | str, *, max_elements: int = 10) -> tuple[dict[str, float], list[str]]:
    """Normalise a user supplied composition and return (fractions, warnings)."""
    warnings: list[str] = []
    raw = parse_formula(comp) if isinstance(comp, str) else {k: float(v) for k, v in comp.items()}
    tot = sum(v for v in raw.values() if v > 0)
    if tot <= 0:
        raise CompositionError("Composition has no positive amounts")
    if isinstance(comp, Mapping) and abs(tot - 100.0) > 0.05 and abs(tot - 1.0) > 1e-3:
        warnings.append(f"Amounts summed to {tot:.3g}; they were normalised to 100 at.%.")
    fr = normalize(raw)
    if len(fr) < 2:
        raise CompositionError("At least two elements are required")
    if len(fr) > max_elements:
        raise CompositionError(f"At most {max_elements} elements are supported")
    for el, f in fr.items():
        if f < 0.005:
            warnings.append(f"{el} is below 0.5 at.% and behaves as a minor addition; models were trained mostly on principal-element alloys.")
    if max(fr.values()) > 0.5:
        warnings.append("One element exceeds 50 at.%; this is outside the usual MPEA definition and data coverage is thin.")
    return fr, warnings
