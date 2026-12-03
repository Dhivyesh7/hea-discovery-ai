"""Build the unified, provenance-preserving measurement table.

Output: data/processed/measurements.csv (long format, one row per measurement) with columns
    record_id, source, source_file, formula_raw, composition_json, comp_key, system, n_elements,
    property, test_mode, test_temp_C, temp_assumed, value, unit, processing_raw, processing_class,
    microstructure_raw, phase_class, grain_size_um, doi, title, year
and data/processed/cleaning_log.json describing every filtering step.

Properties (canonical names):
    hardness      Vickers hardness [HV]   (ULTERA values in Pa converted with 1 HV = 9.80665 MPa)
    ys            0.2% yield strength [MPa]  test_mode T (tension) or C (compression) - never mixed
    uts           ultimate tensile strength [MPa]  (tension only)
    max_strength  maximum compressive strength [MPa]  (compression only; stored, not modelled)
    elongation    tensile elongation to failure [%]   (tension only)
    comp_strain   compressive strain / ductility [%]  (stored, not modelled)
    phase         observed microstructure (phase_class)
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..composition import CompositionError, comp_key, normalize, system_key
from ..descriptors import element_space
from ..paths import PROCESSED, RAW
from .processing import PROC_FEATURES, classify_phase, classify_processing, route_features

HV_PER_PA = 1.0 / 9.80665e6

RANGES = {  # physically plausible ranges used to reject unit/transcription errors
    "hardness": (40, 1500),
    "ys": (5, 7000),
    "uts": (20, 4000),
    "max_strength": (10, 8000),
    "elongation": (0, 120),
    "comp_strain": (0, 100),
}
UNITS = {"hardness": "HV", "ys": "MPa", "uts": "MPa", "max_strength": "MPa", "elongation": "%", "comp_strain": "%", "phase": ""}

ULTERA_MAP = {
    "hardness": ("hardness", ""),
    "tensile yield stress": ("ys", "T"),
    "compressive yield stress": ("ys", "C"),
    "compressive yield strength": ("ys", "C"),
    "uts": ("uts", "T"),
    "ucs": ("max_strength", "C"),
    "ultimate compressive strength": ("max_strength", "C"),
    "tensile ductility": ("elongation", "T"),
    "compressive ductility": ("comp_strain", "C"),
    "compressive plastic strain": ("comp_strain", "C"),
}


def norm_doi(d) -> str:
    if d is None or (isinstance(d, float) and np.isnan(d)):
        return ""
    s = str(d).strip().lower()
    s = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", s)
    return s.strip().rstrip(".")


def _f(x):
    try:
        v = float(str(x).strip())
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- MPEA (Borg 2020)
def load_mpea(root: Path) -> list[dict]:
    df = pd.read_csv(root / "MPEA_dataset.csv")
    c = {k: k for k in df.columns}
    col = lambda name: next(k for k in c if name in k)  # noqa: E731
    out = []
    for i, r in df.iterrows():
        base = {
            "source": "mpea2020",
            "source_file": "MPEA_dataset.csv",
            "source_row": int(i),
            "formula_raw": r[col("FORMULA")],
            "processing_raw": r[col("Processing method")] if pd.notna(r[col("Processing method")]) else None,
            "microstructure_raw": r[col("Microstructure")] if pd.notna(r[col("Microstructure")]) else None,
            "grain_size_um": _f(r[col("grain size")]),
            "doi": norm_doi(r[col("REFERENCE: doi")]),
            "title": r[col("REFERENCE: title")] if pd.notna(r[col("REFERENCE: title")]) else "",
            "year": _f(r[col("REFERENCE: year")]),
        }
        mode = r[col("Type of test")] if pd.notna(r[col("Type of test")]) else ""
        t = _f(r[col("Test temperature")])
        hv = _f(r[col("PROPERTY: HV")])
        if hv is not None:
            out.append({**base, "property": "hardness", "test_mode": "", "test_temp_C": 25.0 if t is None else t,
                        "temp_assumed": t is None, "value": hv})
        for prop_col, tprop, cprop in [("YS (MPa)", "ys", "ys"), ("UTS (MPa)", "uts", "max_strength"),
                                        ("Elongation (%)", "elongation", "comp_strain")]:
            v = _f(r[col(prop_col)])
            if v is None or mode not in ("T", "C"):
                continue
            out.append({**base, "property": tprop if mode == "T" else cprop, "test_mode": mode,
                        "test_temp_C": 25.0 if t is None else t, "temp_assumed": t is None, "value": v})
        if base["microstructure_raw"]:
            out.append({**base, "property": "phase", "test_mode": "", "test_temp_C": None, "temp_assumed": False,
                        "value": None})
    return out


# --------------------------------------------------------------------------- ULTERA contributions
def _read_ultera_csv(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next((k for k, l in enumerate(lines) if l.startswith("id/nickname")), None)
    if start is None:
        return []
    rows = list(csv.reader(io.StringIO("\n".join(lines[start:]))))
    hdr = [h.strip() for h in rows[0][:14]]
    out = []
    for x in rows[1:]:
        if len(x) < 14:
            continue
        if len(x) > 14 and any(v.strip() for v in x[14:]):
            continue  # malformed row with unquoted commas - columns cannot be trusted
        out.append(dict(zip(hdr, [v.strip() for v in x[:14]])))
    return out


def load_ultera(root: Path, log: dict) -> list[dict]:
    out = []
    skipped_files = []
    for path in sorted(root.glob("*.csv")):
        if "DFT" in path.name.upper():
            skipped_files.append(path.name)
            continue
        for k, r in enumerate(_read_ultera_csv(path)):
            src = r.get("Source", "").upper()
            name = r.get("Name", "").strip().lower()
            base = {
                "source": "ultera_amk",
                "source_file": path.name,
                "source_row": k,
                "formula_raw": r.get("Composition", ""),
                "processing_raw": None if r.get("Processing", "None") in ("None", "") else r["Processing"],
                "microstructure_raw": None if r.get("Structure", "None") in ("None", "") else r["Structure"],
                "grain_size_um": None,
                "doi": norm_doi(r.get("DOI")),
                "title": "",
                "year": None,
            }
            if src != "EXP":
                continue
            tK = _f(r.get("Temperature [K]"))
            tC = None if tK is None else round(tK - 273.15, 1)
            if name in ULTERA_MAP:
                prop, mode = ULTERA_MAP[name]
                v = _f(r.get("Value [SI]"))
                unit = r.get("Unit [SI]", "")
                if v is None:
                    continue
                if prop in ("hardness", "ys", "uts", "max_strength"):
                    if unit != "Pa":
                        continue
                    v = v * HV_PER_PA if prop == "hardness" else v / 1e6
                elif unit != "%":
                    continue
                out.append({**base, "property": prop, "test_mode": mode,
                            "test_temp_C": 25.0 if tC is None else tC, "temp_assumed": tC is None, "value": v})
            if base["microstructure_raw"]:
                out.append({**base, "property": "phase", "test_mode": "", "test_temp_C": None,
                            "temp_assumed": False, "value": None})
    log["ultera_skipped_files"] = skipped_files
    return out


# --------------------------------------------------------------------------- manual / lab additions
MANUAL_COLUMNS = ["formula", "property", "test_mode", "test_temp_C", "value", "processing", "microstructure", "doi", "title", "year"]


def load_manual(root: Path) -> list[dict]:
    """Load lab or hand-curated records from data/raw/manual/*.csv (see data/raw/manual/TEMPLATE.csv).

    property: hardness | ys | uts | elongation | max_strength | comp_strain | phase ; test_mode: T, C or blank.
    Units: HV, MPa, %, test temperature in deg C. A DOI (or an internal identifier such as 'lab:2026-001') is required.
    """
    out = []
    if not root.exists():
        return out
    for path in sorted(root.glob("*.csv")):
        if path.name.upper().startswith("TEMPLATE"):
            continue
        df = pd.read_csv(path, dtype=str).fillna("")
        missing = [c for c in ("formula", "property", "doi") if c not in df.columns]
        if missing:
            raise ValueError(f"{path.name}: missing columns {missing}")
        for k, r in df.iterrows():
            prop = r.get("property", "").strip()
            t = _f(r.get("test_temp_C"))
            out.append({
                "source": "manual", "source_file": path.name, "source_row": int(k), "formula_raw": r["formula"],
                "processing_raw": r.get("processing") or None, "microstructure_raw": r.get("microstructure") or None,
                "grain_size_um": None, "doi": norm_doi(r["doi"]), "title": r.get("title", ""), "year": _f(r.get("year")),
                "property": prop, "test_mode": r.get("test_mode", "").strip().upper(),
                "test_temp_C": (None if prop == "phase" else (25.0 if t is None else t)), "temp_assumed": t is None and prop != "phase",
                "value": None if prop == "phase" else _f(r.get("value")),
                "grain_size_um_manual": _f(r.get("grain_size_um")), "cold_reduction_pct": _f(r.get("cold_reduction_pct")),
                "anneal_T_C": _f(r.get("anneal_T_C")), "anneal_t_h": _f(r.get("anneal_t_h")), "hom_T_C": _f(r.get("hom_T_C")),
            })
    return out


# --------------------------------------------------------------------------- Zenodo 10.5281/zenodo.23199438
def load_debnath2026(root: Path, log: dict) -> list[dict]:
    """Debnath, Mishra, Mathew (2026) tensile dataset with processing parameters (CC BY 4.0).

    Columns documented on the record: 15 element fractions, Hom_Temp(K), Hom_Time(h), CR(%), Anneal_Temp(K),
    Anneal_Time(h), YS(Mpa), El(%), composition, doi, url. Download training_dataset_aggregated.csv into
    data/raw/zenodo_23199438/. Rows are tensile tests at room temperature after the stated processing.
    """
    out = []
    n_nodoi = 0
    if not root.exists():
        return out
    for path in sorted(root.glob("*.csv")):
        df = pd.read_csv(path)
        cols = {c.lower().replace(" ", ""): c for c in df.columns}
        g = lambda r, key: r[cols[key]] if key in cols else None  # noqa: E731
        els = [c for c in df.columns if c in ("Al", "Co", "Cr", "Cu", "Fe", "Hf", "Mn", "Mo", "Nb", "Ni", "Ta", "Ti", "V", "W", "Zr")]
        for k, r in df.iterrows():
            comp = {e: float(r[e]) for e in els if pd.notna(r[e]) and float(r[e]) > 0}
            if not comp:
                continue
            formula = "".join(f"{e}{v:g}" for e, v in comp.items())
            hom_K, ann_K, cr = _f(g(r, "hom_temp(k)")), _f(g(r, "anneal_temp(k)")), _f(g(r, "cr(%)"))
            # 293 K in the heat-treatment columns encodes "step not performed"
            hom_K = None if hom_K is None or hom_K <= 300 else hom_K
            ann_K = None if ann_K is None or ann_K <= 300 else ann_K
            doi_raw = str(g(r, "doi") or "")
            m = re.search(r"10\.\d{4,9}/[^'\"\]\s,]+", doi_raw)
            if not m:
                n_nodoi += 1
                continue
            base = {
                "source": "zenodo_23199438", "source_file": path.name, "source_row": int(k), "formula_raw": formula,
                "processing_raw": None, "microstructure_raw": None, "grain_size_um": None,
                "doi": norm_doi(m.group(0)), "title": "", "year": None, "test_mode": "T", "test_temp_C": 25.0, "temp_assumed": True,
                "hom_T_C": None if not hom_K else hom_K - 273.15, "anneal_T_C": None if not ann_K else ann_K - 273.15,
                "anneal_t_h": _f(g(r, "anneal_time(h)")) if ann_K else None, "cold_reduction_pct": cr,
                "hom_t_h": _f(g(r, "hom_time(h)")) if hom_K else None,
                "coarse_hint": "WROUGHT" if (cr or 0) > 0 else ("ANNEAL" if (hom_K or ann_K) else "CAST"),
            }
            ys, el = _f(g(r, "ys(mpa)")), _f(g(r, "el(%)"))
            if ys is not None:
                out.append({**base, "property": "ys", "value": ys})
            if el is not None and el > 0:   # 0 is used for "not reported" (e.g. rows without YS)
                out.append({**base, "property": "elongation", "value": el})
    log["zenodo_23199438"] = {"records_used": len(out), "rows_skipped_without_doi": n_nodoi}
    return out


# --------------------------------------------------------------------------- assembly
def build(raw: Path = RAW, out_dir: Path = PROCESSED) -> pd.DataFrame:
    log: dict = {"steps": []}
    recs = (load_mpea(raw / "mpea2020") + load_ultera(raw / "ultera_amk", log) + load_manual(raw / "manual")
            + load_debnath2026(raw / "zenodo_23199438", log))
    df = pd.DataFrame(recs)
    log["steps"].append({"step": "loaded", "rows": len(df), "by_source": df.source.value_counts().to_dict()})

    space = set(element_space())
    comps, keys, systems, nel, bad = [], [], [], [], []
    for f in df.formula_raw.astype(str):
        try:
            c = normalize(f)
            if not set(c) <= space:
                raise CompositionError("element without descriptor data")
            comps.append(json.dumps({k: round(v, 6) for k, v in c.items()}))
            keys.append(comp_key(c))
            systems.append(system_key(c, 0.001))
            nel.append(sum(1 for v in c.values() if v > 0.001))
            bad.append(False)
        except (CompositionError, KeyError):
            comps.append(None); keys.append(None); systems.append(None); nel.append(0); bad.append(True)
    df["composition_json"], df["comp_key"], df["system"], df["n_elements"] = comps, keys, systems, nel
    unparsable = df[bad].formula_raw.unique().tolist()
    df = df[~np.array(bad)]
    log["steps"].append({"step": "composition parsed", "rows": len(df), "unparsable_formulas": unparsable[:200],
                         "n_unparsable": len(unparsable)})

    # keep multi-principal-element alloys only (>= 3 elements). Binaries are not HEAs and dilute alloys are out of scope.
    df = df[df.n_elements >= 3]
    log["steps"].append({"step": "kept alloys with >=3 elements", "rows": len(df)})

    df = df[df.doi.str.len() > 0]
    log["steps"].append({"step": "dropped rows without DOI", "rows": len(df)})

    for c in ("grain_size_um_manual", "cold_reduction_pct", "anneal_T_C", "anneal_t_h", "hom_T_C", "coarse_hint"):
        if c not in df.columns:
            df[c] = None
    df["grain_size_um"] = df["grain_size_um"].where(df["grain_size_um"].notna(), df["grain_size_um_manual"])
    df["processing_class"] = [classify_processing(p) if p else h for p, h in zip(df.processing_raw, df.coarse_hint)]

    df["phase_class"] = [classify_phase(p) for p in df.microstructure_raw]
    df["unit"] = df.property.map(UNITS)

    # plausibility filter
    mask = pd.Series(True, index=df.index)
    rejected = []
    for prop, (lo, hi) in RANGES.items():
        m = (df.property == prop) & ((df.value < lo) | (df.value > hi))
        rejected += df[m][["source", "source_file", "formula_raw", "property", "value", "doi"]].to_dict("records")
        mask &= ~m
    df = df[mask]
    log["steps"].append({"step": "plausibility ranges", "rows": len(df), "n_rejected": len(rejected), "rejected": rejected[:100]})

    # duplicate removal: same property/mode/alloy/paper/temperature/process with values within 2 %
    df = df.assign(_prio=df.source.map({"mpea2020": 0, "ultera_amk": 1, "zenodo_23199438": 2, "manual": 3}),
                   _t=df.test_temp_C.fillna(-999).round(-1))
    df = df.sort_values(["_prio", "source_row"]).reset_index(drop=True)
    keep = np.ones(len(df), bool)
    gcols = ["property", "test_mode", "comp_key", "doi", "_t", "processing_class"]
    n_dupe = 0
    for _, idx in df.groupby(gcols, dropna=False).groups.items():
        idx = list(idx)
        if len(idx) < 2:
            continue
        sub = df.loc[idx]
        if sub.property.iloc[0] == "phase":
            seen = set()
            for i in idx:
                lab = df.at[i, "phase_class"]
                if lab in seen:
                    keep[i] = False; n_dupe += 1
                seen.add(lab)
            continue
        kept_vals: list[float] = []
        for i in idx:
            v = df.at[i, "value"]
            if any(abs(v - k) <= 0.02 * max(abs(k), 1e-9) for k in kept_vals):
                keep[i] = False; n_dupe += 1
            else:
                kept_vals.append(v)
    df = df[keep].drop(columns=["_prio", "_t"])
    log["steps"].append({"step": "duplicate removal (values within 2% for same alloy/paper/conditions)",
                         "rows": len(df), "n_removed": n_dupe})

    # cross-source duplicates: the Zenodo processing dataset re-reports tests already in MPEA/ULTERA under a
    # different processing label. Keep the Zenodo copy (it has numeric processing parameters), inherit grain size.
    z = df[df.source == "zenodo_23199438"]
    drop_idx, n_x = set(), 0
    if len(z):
        others = df[(df.source != "zenodo_23199438") & (df.test_mode == "T")]
        grp = others.groupby(["comp_key", "doi", "property"]).groups
        for i, r in z.iterrows():
            for j in grp.get((r.comp_key, r.doi, r.property), []):
                if j in drop_idx:
                    continue
                v = df.at[j, "value"]
                if abs(r.value - v) <= 0.02 * max(abs(v), 1e-9):
                    if pd.isna(df.at[i, "grain_size_um"]) and pd.notna(df.at[j, "grain_size_um"]):
                        df.at[i, "grain_size_um"] = df.at[j, "grain_size_um"]
                    drop_idx.add(j)
                    n_x += 1
                    break
        df = df.drop(index=list(drop_idx))
    log["steps"].append({"step": "cross-source duplicates (Zenodo processing dataset vs MPEA/ULTERA)", "rows": len(df), "n_removed": n_x})

    feats = [route_features(r.processing_raw, r.processing_class, r.grain_size_um, r.cold_reduction_pct, r.anneal_T_C,
                            r.anneal_t_h, r.hom_T_C) for r in df.itertuples()]
    df = pd.concat([df.reset_index(drop=True), pd.DataFrame(feats)], axis=1)

    # fill titles/years for ULTERA rows whose DOI also appears in the curated MPEA references
    ref = df[df.title.astype(str).str.len() > 0].drop_duplicates("doi").set_index("doi")
    miss = df.title.astype(str).str.len() == 0
    df.loc[miss, "title"] = df.loc[miss, "doi"].map(ref["title"]).fillna("")
    df.loc[miss, "year"] = df.loc[miss, "doi"].map(ref["year"])

    # some compilations cite papers by a key instead of a DOI (e.g. Chinese-language journals); keep, but flag
    df["ref_is_doi"] = df.doi.str.match(r"^10\.\d{4,9}/")
    df = df.reset_index(drop=True)
    df.insert(0, "record_id", [f"R{i:05d}" for i in range(len(df))])
    cols = ["record_id", "source", "source_file", "source_row", "formula_raw", "composition_json", "comp_key", "system",
            "n_elements", "property", "test_mode", "test_temp_C", "temp_assumed", "value", "unit", "processing_raw",
            "processing_class", "microstructure_raw", "phase_class", "grain_size_um", "cold_reduction_pct", "anneal_T_C", "anneal_t_h", "hom_T_C", "doi", "ref_is_doi",
            "title", "year"] + PROC_FEATURES
    df = df[cols]
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "measurements.csv", index=False)
    log["final"] = summarize(df)
    (out_dir / "cleaning_log.json").write_text(json.dumps(log, indent=2, default=str))
    return df


def summarize(df: pd.DataFrame) -> dict:
    s = {"n_records": int(len(df)), "n_alloys": int(df.comp_key.nunique()), "n_dois": int(df.doi.nunique()),
         "n_records_with_citation_key_only": int((~df.ref_is_doi).sum()),
         "n_systems": int(df.system.nunique()), "by_property": {}}
    for (p, m), g in df.groupby(["property", "test_mode"]):
        k = p + (f"_{m}" if m else "")
        s["by_property"][k] = {"records": int(len(g)), "alloys": int(g.comp_key.nunique()), "dois": int(g.doi.nunique())}
    return s
