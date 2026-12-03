"""CALPHAD phase-equilibrium features from the open SGTE binary collection (Hallstedt, Calphad 89 (2025) 102833).

The merged database `data/calphad/hea_core.tdb` covers the 15 elements in CORE_ELEMENTS using one assessed binary
dataset per element pair (all 105 pairs), the SGTE unary 5.0 element data, and a shared B2 ordering phase. It is a
binary-extrapolation database: no ternary interaction parameters, so multicomponent results are approximate.
See docs/CALPHAD.md for how it was built and validated.

Features for the alloys in the dataset are pre-computed (data/processed/calphad_features.csv). For a new alloy they are
computed live when the optional `pycalphad` package is installed (pip install -r requirements-calphad.txt, a few
seconds per alloy); otherwise they are reported as unavailable and the models fall back to their non-CALPHAD version.
"""
from __future__ import annotations

import collections
import time
from functools import lru_cache
from typing import Mapping

import numpy as np
import pandas as pd

from .composition import comp_key
from .paths import DATA, PROCESSED

CORE_ELEMENTS = ("Al", "Co", "Cr", "Cu", "Fe", "Mn", "Ni", "Ti", "V", "Zr", "Nb", "Mo", "Hf", "Ta", "W")
TDB_PATH = DATA / "calphad" / "hea_core.tdb"
TABLE_PATH = PROCESSED / "calphad_features.csv"

# Targets whose models use CALPHAD inputs: adopted only where composition-grouped CV error fell in all three repeats
# (docs/EXPERIMENTS.md, experiment 9). Hardness, UTS, compressive YS and phase did not improve and do not use them.
CALPHAD_TARGETS = frozenset({"ys_T", "elongation_T"})
FEATURES = ("cal_FCC_1000", "cal_BCCB2_1000", "cal_B2_1000", "cal_IM_1000", "cal_IM_700", "cal_solidus_est_C", "cal_covered")
FEATURE_INFO = {
    "cal_FCC_1000": ("CALPHAD FCC fraction at 1000 °C", "Equilibrium mole fraction of FCC solid solution at 1000 °C."),
    "cal_BCCB2_1000": ("CALPHAD BCC+B2 fraction at 1000 °C", "Equilibrium fraction of disordered BCC plus ordered B2 at 1000 °C."),
    "cal_B2_1000": ("CALPHAD B2 fraction at 1000 °C", "Equilibrium fraction of ordered B2 at 1000 °C."),
    "cal_IM_1000": ("CALPHAD intermetallics at 1000 °C", "Sigma + Laves + mu + other compounds at 1000 °C."),
    "cal_IM_700": ("CALPHAD intermetallics at 700 °C", "Sigma + Laves + mu + other compounds at 700 °C."),
    "cal_solidus_est_C": ("CALPHAD melting start", "Lowest temperature (200 °C steps) with >1 % liquid."),
    "cal_covered": ("CALPHAD available", "1 if all elements are in the CALPHAD database."),
}
TEMPS_C = (700, 1000)
SWEEP_C = tuple(range(800, 3001, 200))
_GROUP = {"FCC_A1": "FCC", "HCP_A3": "HCP", "LIQUID": "LIQ", "BCC_A2": "BCC"}
PHASE_GROUPS = ("FCC", "BCC", "B2", "HCP", "SIGMA", "LAVES", "MU", "OTHER_IM", "LIQ")


def covered(comp: Mapping[str, float]) -> bool:
    return all(el in CORE_ELEMENTS for el, x in comp.items() if x > 0)


def derive(df: pd.DataFrame) -> pd.DataFrame:
    """Add the summary columns used as model inputs to a table of raw CALPHAD results."""
    df = df.copy()
    for t in TEMPS_C:
        df[f"cal_IM_{t}"] = df[[f"cal_{g}_{t}" for g in ("SIGMA", "LAVES", "MU", "OTHER_IM")]].sum(axis=1)
        df[f"cal_BCCB2_{t}"] = df[f"cal_BCC_{t}"] + df[f"cal_B2_{t}"]
    return df


@lru_cache(maxsize=1)
def table() -> pd.DataFrame:
    if not TABLE_PATH.exists():
        return pd.DataFrame(columns=["comp_key"]).set_index("comp_key")
    df = pd.read_csv(TABLE_PATH)
    df = derive(df[df.cal_status == "ok"])
    return df.set_index("comp_key")


def pycalphad_available() -> bool:
    try:
        import pycalphad  # noqa: F401
        return TDB_PATH.exists()
    except ImportError:
        return False


@lru_cache(maxsize=1)
def _database():
    from pycalphad import Database
    return Database(str(TDB_PATH))


_LIVE: dict[str, dict] = {}


def _grp(name: str) -> str:
    if name in _GROUP:
        return _GROUP[name]
    if name.startswith("SIGMA"):
        return "SIGMA"
    if "LAVES" in name:
        return "LAVES"
    if name.startswith("MU"):
        return "MU"
    return "OTHER_IM"


def compute(comp: Mapping[str, float], temps=TEMPS_C, sweep=SWEEP_C, pdens: int = 150) -> dict:
    """Equilibrium phase fractions for one alloy (requires pycalphad). Same procedure as the pre-computed table."""
    from pycalphad import equilibrium, variables as v
    from pycalphad.core.utils import filter_phases, unpack_species

    db = _database()
    comp = {k: float(x) for k, x in comp.items() if x > 0}
    els = sorted(e.upper() for e in comp)
    tot = sum(comp.values())
    comps = els + ["VA"]
    phs = filter_phases(db, unpack_species(db, comps))
    Ts = list(temps) + list(sweep)
    conds = {v.T: [t + 273.15 for t in Ts], v.P: 101325, v.N: 1}
    for e in els[1:]:
        conds[v.X(e)] = comp[e.capitalize()] / tot
    t0 = time.time()
    eq = equilibrium(db, comps, phs, conds, calc_opts={"pdens": pdens})
    P, NP, Y = eq.Phase.values.squeeze(), eq.NP.values.squeeze(), eq.Y.values.squeeze()
    k = len(els)
    out: dict = {}
    liq = []
    for i, t in enumerate(Ts):
        fr: dict = collections.defaultdict(float)
        for j, p in enumerate(P[i]):
            p = str(p)
            f = NP[i][j]
            if not p or np.isnan(f) or f < 1e-4:
                continue
            g = _grp(p)
            if p == "B2_BCC":   # the ordered phase also describes disordered BCC; check sublattice ordering
                g = "B2" if np.nanmax(np.abs(Y[i][j][:k] - Y[i][j][k:2 * k])) > 0.02 else "BCC"
            fr[g] += float(f)
        liq.append(fr.get("LIQ", 0.0))
        if i < len(temps):
            for g in PHASE_GROUPS:
                out[f"cal_{g}_{t}"] = round(fr.get(g, 0.0), 4)
            out[f"cal_nphase_{t}"] = sum(1 for x in fr.values() if x > 0.01)
            out[f"cal_phases_{t}"] = ";".join(f"{g}:{x:.3f}" for g, x in sorted(fr.items(), key=lambda z: -z[1]) if x > 0.01)
    sw = list(zip(sweep, liq[len(temps):]))
    out["cal_solidus_est_C"] = next((t for t, l in sw if l > 0.01), np.nan)
    out["cal_liquidus_est_C"] = next((t for t, l in sw if l > 0.99), np.nan)
    out["cal_status"] = "ok"
    out["cal_seconds"] = round(time.time() - t0, 1)
    return out


def lookup(comp: Mapping[str, float], live: bool = False) -> tuple[dict | None, str]:
    """CALPHAD results for one composition: (row, source) with source in precomputed / live / not_covered / unavailable."""
    if not covered(comp):
        return None, "not_covered"
    tot = sum(x for x in comp.values() if x > 0)
    key = comp_key({k: x / tot for k, x in comp.items() if x > 0})
    T = table()
    if key in T.index:
        return T.loc[key].to_dict(), "precomputed"
    if key in _LIVE:
        return _LIVE[key], "live"
    if live and pycalphad_available():
        try:
            row = derive(pd.DataFrame([compute(comp)])).iloc[0].to_dict()
            _LIVE[key] = row
            return row, "live"
        except Exception:   # numerical failure for an unusual composition: treat as unavailable
            return None, "unavailable"
    return None, "unavailable"


def feature_rows(comps, live: bool = False) -> tuple[pd.DataFrame, np.ndarray]:
    """Model-input CALPHAD columns for a list of compositions, plus a mask of rows whose values are missing although
    the alloy is inside the database's element range (callers use their non-CALPHAD fallback model for those)."""
    rows, missing = [], []
    for c in comps:
        r, src = lookup(c, live=live)
        if r is None:
            rows.append({f: (0.0 if f == "cal_covered" else -1.0) for f in FEATURES})
            missing.append(src == "unavailable")
        else:
            d = {f: float(r[f]) if f in r and pd.notna(r[f]) else -1.0 for f in FEATURES if f != "cal_covered"}
            d["cal_covered"] = 1.0
            rows.append(d)
            missing.append(False)
    return pd.DataFrame(rows, columns=list(FEATURES)), np.array(missing, bool)


def summary(comp: Mapping[str, float], live: bool = True) -> dict:
    """Human-readable CALPHAD block for the predictor page."""
    r, src = lookup(comp, live=live)
    base = {"source": src, "database": "SGTE binary collection (Hallstedt 2025), 15 elements, binary extrapolation"}
    if r is None:
        msg = {"not_covered": "Contains elements outside the CALPHAD database (" + ", ".join(CORE_ELEMENTS) + ").",
               "unavailable": "Not pre-computed for this alloy; install pycalphad (requirements-calphad.txt) for live results."}[src]
        return base | {"available": False, "message": msg}
    phases = {}
    for t in TEMPS_C:
        phases[str(t)] = {g: float(r.get(f"cal_{g}_{t}", 0.0)) for g in PHASE_GROUPS if float(r.get(f"cal_{g}_{t}", 0.0)) > 0.005}
    sol = r.get("cal_solidus_est_C")
    return base | {"available": True, "phases": phases,
                   "solidus_est_C": None if sol is None or pd.isna(sol) else float(sol),
                   "caveat": "Equilibrium prediction from binary data only (no ternary terms). Cast alloys are often not "
                             "at equilibrium. Phase-class agreement with reported microstructures: ~76 % (docs/CALPHAD.md)."}


def status() -> dict:
    T = table()
    return {"database": str(TDB_PATH.relative_to(DATA.parent)) if TDB_PATH.exists() else None, "elements": list(CORE_ELEMENTS),
            "precomputed_alloys": int(len(T)), "live_available": pycalphad_available(), "used_by": sorted(CALPHAD_TARGETS)}
