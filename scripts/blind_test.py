"""Blind test: predict alloys published after the training data were assembled and compare with measurements.

Add rows to data/blind_test/blind_test.csv (one row per measured property; never add these alloys to the training
data). Then run:   python scripts/blind_test.py      -> models/blind_test.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hea.composition import comp_key, normalize  # noqa: E402
from hea.paths import DATA, MODELS  # noqa: E402
from hea.services.predictor import Predictor  # noqa: E402

PMAP = {("hardness", ""): "hardness", ("ys", "C"): "ys_C", ("ys", "T"): "ys_T", ("uts", "T"): "uts_T", ("elongation", "T"): "elongation_T"}


def main():
    df = pd.read_csv(DATA / "blind_test" / "blind_test.csv", dtype=str).fillna("")
    P = Predictor()
    known = set(P.meas.comp_key)
    rows = []
    for _, r in df.iterrows():
        key = PMAP.get((r.property, r.test_mode))
        if key is None:
            continue
        res = P.predict([r.formula], r.processing or "as_cast", float(r.test_temp_C or 25), neighbours=1)[0]
        p = res["properties"][key]
        y = float(r.value)
        rows.append({"alloy": r.formula, "property": key, "label": p["label"], "unit": p["unit"], "measured": y,
                     "measured_sd": float(r.sd) if r.sd else None, "predicted": p["value"], "interval90": p["interval90"],
                     "inside90": p["interval90"][0] <= y <= p["interval90"][1], "error_pct": 100 * (p["value"] - y) / y,
                     "domain": p["applicability"]["status"], "phase_measured": r.phase_measured,
                     "phase_predicted": res["phase"]["predicted"] if res["phase"] else None,
                     "physics_ss_MPa": res["physics"]["phys_ss_vec"]["value"], "in_training_data": comp_key(normalize(r.formula)) in known,
                     "nearest_known": res["similar_alloys"][0]["formula"], "nearest_distance_atpct": res["similar_alloys"][0]["distance_atpct"],
                     "doi": r.doi})
    errs = np.array([abs(x["error_pct"]) for x in rows])
    summary = {"n_alloys": len({x["alloy"] for x in rows}), "n_values": len(rows),
               "inside90": float(np.mean([x["inside90"] for x in rows])), "mean_abs_error_pct": float(errs.mean()),
               "mean_signed_error_pct": float(np.mean([x["error_pct"] for x in rows])),
               "phase_correct": float(np.mean([x["phase_predicted"] and x["phase_predicted"] in x["phase_measured"].replace(" ", "") for x in rows])),
               "any_in_training": any(x["in_training_data"] for x in rows)}
    (MODELS / "blind_test.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, default=str))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
