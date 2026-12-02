"""Research-paper and literature explorer over the curated measurement table.

Every record comes from a source dataset row that carries the original DOI. Titles are shown only when a
source provides them (the MPEA dataset resolved titles via Crossref); otherwise only the DOI is shown.
Nothing here is generated.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..composition import CompositionError, normalize, pretty
from ..descriptors import to_matrix


def _clean(v):
    if isinstance(v, float) and np.isnan(v):
        return None
    if isinstance(v, np.generic):
        return v.item()
    return v


def search(meas: pd.DataFrame, query: str = "", elements: list[str] | None = None, mode: str = "contains",
           prop: str | None = None, doi: str | None = None, near: str | None = None, max_dist: float = 0.10,
           limit: int = 50) -> dict:
    df = meas
    note = None
    if doi:
        df = df[df.doi.str.contains(doi.strip().lower(), regex=False)]
    if prop:
        p, m = (prop.rsplit("_", 1) if prop.endswith(("_T", "_C")) else (prop, ""))
        df = df[df.property == p]
        if m:
            df = df[df.test_mode == m]
    if elements:
        els = set(elements)
        sys_sets = df.system.str.split("-").apply(set)
        if mode == "exact":
            df = df[sys_sets == els]
        else:
            df = df[sys_sets.apply(lambda s: els <= s)]
    if query:
        q = query.strip().lower()
        df = df[df.title.str.lower().str.contains(q, regex=False) | df.doi.str.contains(q, regex=False)
                | df.formula_raw.astype(str).str.lower().str.contains(q, regex=False)]
    dist = None
    if near:
        try:
            c = normalize(near)
            u = df.drop_duplicates("comp_key")
            C = to_matrix([json.loads(s) for s in u.composition_json])
            dd = np.abs(C - to_matrix([c])[0][None, :]).sum(axis=1) / 2
            keep = dict(zip(u.comp_key, dd))
            df = df[df.comp_key.map(keep) <= max_dist]
            dist = keep
            note = f"Alloys within {max_dist * 100:.0f} at.% of {pretty(c)}"
        except (CompositionError, KeyError) as e:
            return {"papers": [], "n_records": 0, "n_papers": 0, "error": str(e)}
    papers = []
    for d, g in df.groupby("doi"):
        alloys = sorted(set(g.formula_raw.astype(str)))
        rec = []
        for _, r in g[g.property != "phase"].iterrows():
            rec.append({"formula": str(r.formula_raw), "comp_key": r.comp_key, "property": r.property,
                        "test_mode": r.test_mode, "temp_C": _clean(r.test_temp_C), "value": _clean(r.value), "unit": r.unit,
                        "processing": _clean(r.processing_raw), "processing_class": _clean(r.processing_class),
                        "distance_atpct": round(dist[r.comp_key] * 100, 1) if dist else None})
        phases = [{"formula": str(r.formula_raw), "microstructure": _clean(r.microstructure_raw), "phase_class": _clean(r.phase_class),
                   "processing": _clean(r.processing_raw)} for _, r in g[g.property == "phase"].iterrows()]
        papers.append({"doi": d, "url": f"https://doi.org/{d}" if d.startswith("10.") else None, "title": g.title.iloc[0] or None,
                       "year": _clean(g.year.dropna().iloc[0]) if g.year.notna().any() else None,
                       "sources": sorted(g.source.unique().tolist()), "alloys": alloys[:30], "n_alloys": len(alloys),
                       "measurements": rec[:200], "phases": phases[:100], "n_records": int(len(g))})
    papers.sort(key=lambda p: (-(p["year"] or 0), p["doi"]))
    return {"papers": papers[:limit], "n_papers": len(papers), "n_records": int(len(df)), "note": note}


def stats(meas: pd.DataFrame) -> dict:
    from collections import Counter
    el = Counter()
    for s in meas.drop_duplicates("comp_key").composition_json:
        for e, v in json.loads(s).items():
            if v > 0.001:
                el[e] += 1
    by = {}
    for (p, m), g in meas.groupby(["property", "test_mode"]):
        k = p + (f"_{m}" if m else "")
        v = g.value.dropna()
        by[k] = {"records": int(len(g)), "alloys": int(g.comp_key.nunique()), "papers": int(g.doi.nunique()),
                 "min": _clean(v.min()) if len(v) else None, "median": _clean(v.median()) if len(v) else None,
                 "max": _clean(v.max()) if len(v) else None,
                 "hist": np.histogram(v, bins=24)[0].tolist() if len(v) else [],
                 "edges": np.histogram(v, bins=24)[1].tolist() if len(v) else []}
    years = meas.drop_duplicates("doi").year.dropna().astype(int).value_counts().sort_index()
    return {
        "n_records": int(len(meas)), "n_alloys": int(meas.comp_key.nunique()), "n_papers": int(meas.doi.nunique()),
        "n_systems": int(meas.system.nunique()), "element_counts": dict(el.most_common()),
        "by_property": by, "by_source": meas.source.value_counts().to_dict(),
        "n_elements_hist": meas.drop_duplicates("comp_key").n_elements.value_counts().sort_index().to_dict(),
        "processing": meas.processing_class.fillna("unknown").value_counts().to_dict(),
        "phase": meas[meas.property == "phase"].phase_class.fillna("unclassified").value_counts().to_dict(),
        "years": {int(k): int(v) for k, v in years.items()},
        "top_systems": meas.drop_duplicates("comp_key").system.value_counts().head(15).to_dict(),
    }
