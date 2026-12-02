"""Elemental property lookup (Magpie / Miracle radii / Takeuchi-Inoue mixing enthalpies)."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .paths import RESOURCES


@lru_cache(maxsize=1)
def element_table() -> pd.DataFrame:
    return pd.read_csv(RESOURCES / "elements.csv").set_index("symbol")


@lru_cache(maxsize=1)
def mixing_table() -> dict[frozenset, float]:
    m = pd.read_csv(RESOURCES / "mixing_enthalpy.csv")
    return {frozenset((a, b)): float(h) for a, b, h in m.itertuples(index=False)}


ELEMENTS: frozenset[str] = frozenset(element_table().index)

# Properties a descriptor calculation needs. Elements missing any of these cannot be featurised.
REQUIRED = ["miracle_radius_pm", "electronegativity", "melting_K", "vec", "atomic_weight", "density_g_cm3"]


@lru_cache(maxsize=1)
def supported_elements() -> list[str]:
    t = element_table()
    ok = t[REQUIRED].notna().all(axis=1)
    return [s for s in t.index if ok[s]]


def pair_enthalpy(a: str, b: str) -> float | None:
    if a == b:
        return 0.0
    return mixing_table().get(frozenset((a, b)))


def periodic_layout() -> list[dict]:
    """Element list with group/period for drawing a periodic table (lanthanides/actinides in rows 8/9)."""
    t = element_table()
    sup = set(supported_elements())
    out = []
    for sym, r in t.iterrows():
        z = int(r["Z"])
        period, group = r["period"], r["group"]
        if 57 <= z <= 71:
            row, col = 8, z - 57 + 3
        elif 89 <= z <= 94:
            row, col = 9, z - 89 + 3
        else:
            row, col = int(period), int(group)
        out.append({
            "symbol": sym, "Z": z, "row": row, "col": col,
            "supported": sym in sup,
            "radius_pm": None if pd.isna(r["miracle_radius_pm"]) else float(r["miracle_radius_pm"]),
            "electronegativity": None if pd.isna(r["electronegativity"]) else float(r["electronegativity"]),
            "melting_K": None if pd.isna(r["melting_K"]) else float(r["melting_K"]),
            "vec": None if pd.isna(r["vec"]) else float(r["vec"]),
        })
    return out


def vector(prop: str, symbols: list[str]) -> np.ndarray:
    return element_table().loc[symbols, prop].to_numpy(dtype=float)
