"""Feature matrix construction shared by training, prediction and inverse design."""
from __future__ import annotations

import json
from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

from ..data.processing import PROCESS_CLASSES
from ..descriptors import DESCRIPTOR_NAMES, compute_matrix, element_space, to_matrix


def frac_name(el: str) -> str:
    return f"x_{el}"


def feature_names(vocab: Sequence[str], temp_feature: bool) -> list[str]:
    names = [frac_name(e) for e in vocab] + ["x_other"] + list(DESCRIPTOR_NAMES)
    names += [f"proc_{p}" for p in PROCESS_CLASSES]
    if temp_feature:
        names.append("test_temp_C")
    return names


def build_from_matrix(C: np.ndarray, vocab: Sequence[str], processing: Sequence[str | None] | str | None,
                      temps: Sequence[float] | float | None, temp_feature: bool) -> pd.DataFrame:
    space = element_space()
    idx = [space.index(e) for e in vocab]
    n = len(C)
    X = {frac_name(e): C[:, i] for e, i in zip(vocab, idx)}
    X["x_other"] = np.clip(1.0 - C[:, idx].sum(axis=1), 0, 1)
    desc = compute_matrix(C)
    for k in DESCRIPTOR_NAMES:
        X[k] = desc[k].to_numpy()
    if processing is None or isinstance(processing, str):
        processing = [processing] * n
    for p in PROCESS_CLASSES:
        X[f"proc_{p}"] = np.array([1.0 if q == p else 0.0 for q in processing])
    if temp_feature:
        if temps is None:
            temps = 25.0
        X["test_temp_C"] = np.broadcast_to(np.asarray(temps, float), (n,)).copy()
    return pd.DataFrame(X)[feature_names(vocab, temp_feature)]


def build(comps: Iterable[Mapping[str, float]], vocab: Sequence[str], processing=None, temps=None,
          temp_feature: bool = False) -> pd.DataFrame:
    return build_from_matrix(to_matrix(comps), vocab, processing, temps, temp_feature)


def comps_from_json(series: Iterable[str]) -> list[dict]:
    return [json.loads(s) for s in series]
