"""External validation on the Iowa State dataset (Zenodo 10.5281/zenodo.7675806).

The dataset lists alloys and Vickers hardness compiled from three reviews, without per-row references or
processing, so it is NOT used for training. Alloys that do not appear anywhere in our training data are an
independent benchmark: the model has never seen them. Results go to models/external_validation.json.

Download Alloy_features_all_data_hardness.csv from https://zenodo.org/records/7675806 into
data/raw/zenodo_7675806/ and run:  python scripts/external_check.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hea.composition import comp_key, normalize  # noqa: E402
from hea.ml.evaluate import regression_metrics  # noqa: E402
from hea.paths import MODELS, RAW  # noqa: E402
from hea.services.predictor import Predictor  # noqa: E402


def main():
    path = RAW / "zenodo_7675806" / "Alloy_features_all_data_hardness.csv"
    if not path.exists():
        print(f"missing {path}")
        return
    x = pd.read_csv(path, encoding="latin-1")
    x = x[pd.to_numeric(x["ID"], errors="coerce").notna()].copy()
    P = Predictor()
    known = set(P.meas.comp_key)
    rows = []
    for a, v in zip(x["Alloy"], x["Hardness (HV)"]):
        try:
            c = normalize(a)
        except Exception:
            continue
        k = comp_key(c)
        if k not in known:
            rows.append((a, c, k, float(v)))
    seen, uniq = set(), []
    for r in rows:
        if r[2] not in seen:
            seen.add(r[2])
            uniq.append(r)
    res = P.predict([r[1] for r in uniq], "as_cast", 25)
    y = np.array([r[3] for r in uniq])
    p = np.array([q["properties"]["hardness"]["value"] for q in res])
    cov = {}
    for lvl in ("68", "90", "95"):
        lo = np.array([q["properties"]["hardness"][f"interval{lvl}"][0] for q in res])
        hi = np.array([q["properties"]["hardness"][f"interval{lvl}"][1] for q in res])
        cov[lvl] = float(np.mean((y >= lo) & (y <= hi)))
    out = {
        "dataset": "Iowa State MPEA hardness (doi:10.5281/zenodo.7675806)",
        "n_rows": int(len(x)), "n_unseen_alloys": int(len(uniq)),
        "metrics": regression_metrics(y, p, 50.0), "interval_coverage": cov,
        "alloys": [{"alloy": r[0], "measured": r[3], "predicted": float(pp),
                    "domain": q["overall_domain"]} for r, pp, q in zip(uniq, p, res)],
        "note": "Processing is not reported in this dataset; predictions assume the as-cast route.",
    }
    (MODELS / "external_validation.json").write_text(json.dumps(out, indent=2))
    m = out["metrics"]
    print(f"{len(uniq)} unseen alloys: MAE {m['mae']:.1f} HV, R2 {m['r2']:.2f}, 90% interval coverage {cov['90']:.2f}")


if __name__ == "__main__":
    main()
