"""Per-target training tables built from data/processed/measurements.csv."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd

from ..paths import PROCESSED
from . import features as F
from .targets import TARGETS, TargetSpec

MIN_ALLOYS_FOR_VOCAB = 10


@lru_cache(maxsize=1)
def measurements() -> pd.DataFrame:
    df = pd.read_csv(PROCESSED / "measurements.csv", keep_default_na=True)
    df["test_mode"] = df["test_mode"].fillna("")
    df["title"] = df["title"].fillna("")
    return df


def element_vocab(df: pd.DataFrame | None = None, min_alloys: int = MIN_ALLOYS_FOR_VOCAB) -> list[str]:
    """Elements present (>0.1 at.%) in at least `min_alloys` distinct alloys get their own fraction feature."""
    df = measurements() if df is None else df
    cnt: Counter = Counter()
    for comp in F.comps_from_json(df.drop_duplicates("comp_key").composition_json):
        for el, v in comp.items():
            if v > 0.001:
                cnt[el] += 1
    return sorted(el for el, n in cnt.items() if n >= min_alloys)


def target_frame(spec: TargetSpec, df: pd.DataFrame | None = None) -> pd.DataFrame:
    df = measurements() if df is None else df
    d = df[df.property == spec.prop]
    if spec.test_mode:
        d = d[d.test_mode == spec.test_mode]
    if spec.kind == "classification":
        d = d[d.phase_class.isin(spec.classes)]
    else:
        d = d[d.value.notna()]
    if spec.rt_only:
        d = d[(d.test_temp_C >= 10) & (d.test_temp_C <= 50)]
    return d.reset_index(drop=True)


def uses_calphad(spec: TargetSpec) -> bool:
    from ..calphad import CALPHAD_TARGETS
    return spec.key in CALPHAD_TARGETS


def xy(spec: TargetSpec, vocab: list[str], df: pd.DataFrame | None = None, calphad: bool | None = None):
    d = target_frame(spec, df)
    comps = F.comps_from_json(d.composition_json)
    temps = d.test_temp_C.to_numpy(float) if spec.temp_feature else None
    from ..data.processing import PROC_FEATURES
    procs = [{**{k: float(getattr(r, k)) for k in PROC_FEATURES}, "_class": r.processing_class if isinstance(r.processing_class, str) else None}
             for r in d.itertuples()]
    cal = uses_calphad(spec) if calphad is None else calphad
    X = F.build(comps, vocab, processing=procs, temps=temps, temp_feature=spec.temp_feature, calphad=cal)
    y = d.phase_class.to_numpy() if spec.kind == "classification" else d.value.to_numpy(float)
    groups = {"composition": d.comp_key.to_numpy(), "publication": d.doi.to_numpy(), "system": d.system.to_numpy()}
    return X, y, groups, d


def transform(spec: TargetSpec, y):
    return np.log1p(y) if spec.transform == "log1p" else np.asarray(y, float)


def inverse(spec: TargetSpec, z):
    return np.expm1(z) if spec.transform == "log1p" else np.asarray(z, float)


def all_specs():
    return TARGETS
