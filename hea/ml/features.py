"""Feature matrix construction shared by training, prediction and inverse design."""
from __future__ import annotations

import json
from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

from ..data.processing import PROC_FEATURES, PROCESS_CLASSES, coarse_from_features, user_processing
from ..descriptors import DESCRIPTOR_NAMES, compute_matrix, element_space, to_matrix
from .. import calphad as CAL
from ..physics import PHYS_NAMES
from ..physics import compute as physics_compute


# Physics-based strengthening features (hea/physics.py) were evaluated as model inputs and as a residual baseline
# (docs/EXPERIMENTS.md). They did not improve nested grouped-CV accuracy, so they are off by default and shown
# separately as an independent physics cross-check. Set to True and retrain to include them.
INCLUDE_PHYSICS = False


def frac_name(el: str) -> str:
    return f"x_{el}"


def feature_names(vocab: Sequence[str], temp_feature: bool, calphad: bool = False) -> list[str]:
    names = [frac_name(e) for e in vocab] + ["x_other"] + list(DESCRIPTOR_NAMES)
    names += [f"proc_{p}" for p in PROCESS_CLASSES]
    names += list(PROC_FEATURES)
    if INCLUDE_PHYSICS:
        names += list(PHYS_NAMES)
    if calphad:
        names += list(CAL.FEATURES)
    if temp_feature:
        names.append("test_temp_C")
    return names


def build_from_matrix(C: np.ndarray, vocab: Sequence[str], processing: Sequence[str | None] | str | None,
                      temps: Sequence[float] | float | None, temp_feature: bool, calphad: bool = False,
                      calphad_live: bool = False) -> pd.DataFrame:
    """Feature matrix. With calphad=True the CALPHAD columns are added (pre-computed values, or live pycalphad results
    when calphad_live=True and pycalphad is installed); the frame's attrs["calphad_missing"] marks rows whose CALPHAD
    values were unavailable although the alloy lies inside the database's element range."""
    space = element_space()
    idx = [space.index(e) for e in vocab]
    n = len(C)
    X = {frac_name(e): C[:, i] for e, i in zip(vocab, idx)}
    X["x_other"] = np.clip(1.0 - C[:, idx].sum(axis=1), 0, 1)
    desc = compute_matrix(C)
    for k in DESCRIPTOR_NAMES:
        X[k] = desc[k].to_numpy()
    if processing is None or isinstance(processing, (str, dict)):
        processing = [processing] * n
    feats = [as_process_features(q) for q in processing]
    for p in PROCESS_CLASSES:
        X[f"proc_{p}"] = np.array([1.0 if f["_class"] == p else 0.0 for f in feats])
    for k in PROC_FEATURES:
        X[k] = np.array([f[k] for f in feats], float)
    if INCLUDE_PHYSICS:
        grain = np.array([10 ** f["p_grain_log10_um"] if f["p_grain_known"] else 0.0 for f in feats])
        ph = physics_compute(C, temps if (temp_feature and temps is not None) else 25.0, grain)
        for k in PHYS_NAMES:
            X[k] = ph[k].to_numpy()
    missing = np.zeros(n, bool)
    if calphad:
        comps = [{e: float(C[i, j]) for j, e in enumerate(space) if C[i, j] > 0} for i in range(n)]
        cal, missing = CAL.feature_rows(comps, live=calphad_live)
        for k in CAL.FEATURES:
            X[k] = cal[k].to_numpy()
    if temp_feature:
        if temps is None:
            temps = 25.0
        X["test_temp_C"] = np.broadcast_to(np.asarray(temps, float), (n,)).copy()
    df = pd.DataFrame(X)[feature_names(vocab, temp_feature, calphad)]
    df.attrs["calphad_missing"] = missing
    return df


def build(comps: Iterable[Mapping[str, float]], vocab: Sequence[str], processing=None, temps=None,
          temp_feature: bool = False, calphad: bool = False, calphad_live: bool = False) -> pd.DataFrame:
    return build_from_matrix(to_matrix(comps), vocab, processing, temps, temp_feature, calphad, calphad_live)


def comps_from_json(series: Iterable[str]) -> list[dict]:
    return [json.loads(s) for s in series]


_CACHE: dict = {}


def as_process_features(q) -> dict:
    """Accept a coarse class / preset string, a user processing dict, or an already-encoded feature dict."""
    if isinstance(q, dict) and "p_melt" in q:
        f = dict(q)
        f.setdefault("_class", coarse_from_features(f))
        return f
    key = q if isinstance(q, str) or q is None else repr(sorted(q.items()))
    if key not in _CACHE:
        if q is None:
            q = "as_cast"
        d, coarse, _ = user_processing(q)
        d["_class"] = coarse
        _CACHE[key] = d
    return _CACHE[key]
