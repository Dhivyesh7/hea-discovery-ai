"""After training: global SHAP importances, measurement-scatter 'noise floor' and docs/MODEL_REPORT.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hea.ml import dataset as DS  # noqa: E402
from hea.ml import explain as EX  # noqa: E402
from hea.ml.targets import TARGETS  # noqa: E402
from hea.paths import DOCS, MODELS  # noqa: E402
from hea.services.predictor import Predictor  # noqa: E402


def noise_floor(key: str) -> dict:
    """Spread of repeated measurements of the same alloy + processing class (+ temperature for ys_C)."""
    spec = TARGETS[key]
    d = DS.target_frame(spec)
    cols = ["comp_key", "processing_class"] + (["test_temp_C"] if spec.temp_feature else [])
    g = d.groupby(cols, dropna=False)["value"]
    dev = (d["value"] - g.transform("mean"))[g.transform("count") >= 2]
    rel = (dev.abs() / g.transform("mean")[g.transform("count") >= 2])
    n_groups = int((g.count() >= 2).sum())
    if len(dev) == 0:
        return {"n_groups": 0}
    return {"n_groups": n_groups, "n_records": int(len(dev)), "mean_abs_dev": float(dev.abs().mean()),
            "within_10pct_of_group_mean": float((rel <= 0.10).mean()), "within_20pct_of_group_mean": float((rel <= 0.20).mean())}


def main():
    P = Predictor()
    imp, floors = {}, {}
    for k, b in P.bundles.items():
        spec = b["spec"]
        tr = P._train[k]
        if spec.kind == "classification":
            model = b["model"]
            # explain P(predicted class) is less interpretable; use mean |SHAP| of P(FCC) and P(BCC)
            cls = list(model.classes_)
            out = {}
            for c in ("FCC", "BCC"):
                j = cls.index(c)
                wrapped = type("M", (), {"feature_names_in_": model.feature_names_in_,
                                         "predict": lambda self, X, j=j: model.predict_proba(X)[:, j]})()
                gi = EX.global_importance(wrapped, b["feature_names"], tr["X"], tr["background"], n=30)
                for f, v in gi.items():
                    out[f] = out.get(f, 0) + v / 2
            imp[k] = dict(sorted(out.items(), key=lambda kv: -kv[1]))
        else:
            inv = (lambda z, s=spec: DS.inverse(s, z)) if spec.transform != "none" else None
            imp[k] = EX.global_importance(b["model"], b["feature_names"], tr["X"], tr["background"], inverse=inv, n=40)
            floors[k] = noise_floor(k)
        print("importance", k, list(imp[k])[:5])
    (MODELS / "global_importance.json").write_text(json.dumps(imp, indent=2))
    m = json.loads((MODELS / "metrics.json").read_text())
    m["noise_floor"] = floors
    m["risk_coverage"] = risk_coverage()
    (MODELS / "metrics.json").write_text(json.dumps(m, indent=2, default=str))
    write_report(m, imp)


def risk_coverage() -> dict:
    """MAE when only the most confident x % of out-of-fold predictions are kept, vs. a random x % (Yuan et al. 2026)."""
    out = {}
    for k in ("hardness", "ys_T", "uts_T", "elongation_T", "ys_C"):
        p = MODELS / f"oof_{k}.csv"
        if not p.exists():
            continue
        o = pd.read_csv(p)
        o["err"] = (o.pred - o.y).abs()
        o = o.sort_values("sigma_t")
        n = len(o)
        out[k] = {str(c): float(o.iloc[: int(n * c)].err.mean()) for c in (1.0, 0.9, 0.8, 0.7)}
        out[k]["random_80"] = float(np.mean([o.sample(int(n * 0.8), random_state=s_).err.mean() for s_ in range(50)]))
    return out


def f(v, d=1):
    return "–" if v is None else f"{v:,.{d}f}"


def write_report(m: dict, imp: dict):
    L = ["# Model performance report", "",
         f"Generated from `models/metrics.json` (trained {m['trained_at'][:19]} UTC, seed {m['seed']}, "
         f"{m['n_iter']} random-search draws per learner and outer fold{', fast mode: 150 trees' if m.get('fast_mode') else ''}).", "",
         "All scores are **out-of-sample for unseen alloys**: nested 5-fold cross-validation with folds grouped by composition "
         "(every record of an alloy, from any paper, is in the same fold) and hyper-parameters tuned only inside the training folds.", "",
         "## Summary", "",
         "| Property | Records / alloys / papers | Selected learner | MAE | RMSE | R² | within ±10 % | within ±20 % | within abs. tol. | 90 % PI coverage | 95 % PI coverage |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, t in m["targets"].items():
        if t["spec"]["kind"] != "regression":
            continue
        v = t["validation"]["composition_grouped_nested"]
        c = t["uncertainty"]["heldout_group_coverage"]
        L.append(f"| {t['spec']['label']} ({t['spec']['unit']}) | {t['n_records']} / {t['n_alloys']} / {t['n_dois']} | {t['selected']} | {f(v['mae'])} | {f(v['rmse'])} | "
                 f"{f(v['r2'], 3)} | {v['within_10pct'] * 100:.0f} % | {v['within_20pct'] * 100:.0f} % | {v['within_abs_tol'] * 100:.0f} % (±{v['abs_tolerance']:g}) | "
                 f"{c['0.9']['mean'] * 100:.1f} % | {c['0.95']['mean'] * 100:.1f} % |")
    ph = m["targets"].get("phase")
    if ph:
        v = ph["validation"]["composition_grouped_nested"]
        L += ["", f"**Phase classifier** ({ph['selected']}, {ph['n_records']} observations of {ph['n_alloys']} alloys): accuracy {v['accuracy']:.3f}, "
              f"balanced accuracy {v['balanced_accuracy']:.3f}, macro-F1 {v['macro_f1']:.3f}. The empirical VEC rule on the same data: balanced accuracy "
              f"{ph['vec_rule_baseline']['balanced_accuracy']:.3f}.", "",
              "Confusion matrix (rows = reported, columns = predicted; " + ", ".join(v["labels"]) + "):", "", "```"]
        L += ["  ".join(f"{x:5d}" for x in row) for row in v["confusion_matrix"]] + ["```"]
    versions = []
    for tag, fn, desc in [("v1", "metrics_v1.json", "coarse processing classes"),
                          ("v2", "metrics_v2.json", "+ processing-history inputs"),
                          ("v3", "metrics_v3.json", "+ Zenodo processing-parameter data")]:
        fp = MODELS / "previous" / fn
        if fp.exists():
            versions.append((tag, json.loads(fp.read_text()), desc))
    if versions:
        cur = f"v{len(versions) + 1}"
        L += ["", "## Model versions", "",
              "v1: five coarse processing classes. v2: + detailed processing history (route steps, grain size, numeric parameters). "
              "v3: + Zenodo processing-parameter dataset (doi:10.5281/zenodo.23199438). v4: + CALPHAD phase inputs for tensile yield "
              "strength and elongation (docs/CALPHAD.md); other properties unchanged. Same nested, composition-grouped protocol. "
              "Note that v3 is evaluated on a larger tensile dataset, so its scores are not on identical test alloys.", "",
              "| Property | " + " | ".join(f"{t} MAE / R²" for t, _, _ in versions) + f" | {cur} MAE / R² |",
              "|---|" + "---|" * (len(versions) + 1)]
        for k, t in m["targets"].items():
            if t["spec"]["kind"] != "regression":
                continue
            cells = []
            for _, pm, _ in versions:
                a = pm.get("targets", {}).get(k, {}).get("validation", {}).get("composition_grouped_nested")
                cells.append(f"{f(a['mae'])} / {f(a['r2'], 3)}" if a else "–")
            b = t["validation"]["composition_grouped_nested"]
            L.append(f"| {t['spec']['label']} ({t['n_records']} rec.) | " + " | ".join(cells) + f" | {f(b['mae'])} / {f(b['r2'], 3)} |")
    ext = MODELS / "external_validation.json"
    if ext.exists():
        e = json.loads(ext.read_text())
        L += ["", "## External validation (never used for training)", "",
              f"{e['dataset']}: {e['n_unseen_alloys']} alloys absent from the training data. Hardness MAE {e['metrics']['mae']:.1f} HV, "
              f"R² {e['metrics']['r2']:.2f}; measured value inside the 68/90/95 % interval for "
              f"{e['interval_coverage']['68'] * 100:.0f} / {e['interval_coverage']['90'] * 100:.0f} / {e['interval_coverage']['95'] * 100:.0f} % of alloys. "
              + e["note"]]
    if m.get("risk_coverage"):
        L += ["", "## Does the uncertainty rank errors? (risk–coverage)", "",
              "Out-of-fold predictions sorted by predicted uncertainty; MAE when keeping only the most confident share, "
              "compared with keeping a random 80 %.", "", "| Property | 100 % | 90 % | 80 % | 70 % | random 80 % |", "|---|---|---|---|---|---|"]
        for k, rc in m["risk_coverage"].items():
            L.append(f"| {m['targets'][k]['spec']['label']} | {f(rc['1.0'])} | {f(rc['0.9'])} | {f(rc['0.8'])} | {f(rc['0.7'])} | {f(rc['random_80'])} |")
    bt = MODELS / "blind_test.json"
    if bt.exists():
        b = json.loads(bt.read_text())
        L += ["", "## Blind test on alloys published after training", "",
              f"{b['summary']['n_alloys']} alloys / {b['summary']['n_values']} measured values (none in the training data). "
              f"Inside the 90 % interval: {b['summary']['inside90'] * 100:.0f} %; mean absolute error {b['summary']['mean_abs_error_pct']:.1f} % "
              f"(signed {b['summary']['mean_signed_error_pct']:+.1f} %: systematic under-prediction); phase correct: {b['summary']['phase_correct'] * 100:.0f} %.", "",
              "| Alloy | Property | Measured | Predicted (90 % interval) | Error | Physics estimate |", "|---|---|---|---|---|---|"]
        for r in b["rows"]:
            phys = f"{r['physics_ss_MPa']:.0f} MPa" if r["property"].startswith("ys") else ""
            L.append(f"| {r['alloy']} | {r['label']} | {r['measured']:.0f} {r['unit']} | {r['predicted']:.0f} ({r['interval90'][0]:.0f}–{r['interval90'][1]:.0f}) | "
                     f"{r['error_pct']:+.1f} % | {phys} |")
        L += ["", "Source: Yuan et al., Front. Mater. 13 (2026), doi:10.3389/fmats.2026.1933571 (vacuum arc melted, as-cast)."]
    L += ["", "## Is ~95 % reliability achieved?", "",
          "No - not for point predictions, and no such claim is made. What *is* achieved:", "",
          "* The conformal prediction intervals are **calibrated**: on held-out alloy groups the 95 % interval contains the measured value about 95 % of the time (table above). "
          "A user can therefore rely on the *interval* at the stated level, not on the point value.",
          "* Hardness and compressive yield strength reach R² ≈ 0.8 on unseen alloys. Tensile yield strength, UTS and especially elongation are much harder "
          "(processing, grain size, defects and test details are only coarsely captured), so their intervals are wide.",
          "* The only test on alloys synthesised after training is the three-alloy blind test above (all inside the 90 % intervals, but biased low). No alloy designed by this platform has been made and tested; a larger prospective test is required before any accuracy claim.", "",
          "### Measurement-scatter context", "",
          "Repeated measurements of the *same* composition with the *same* processing class already disagree, which bounds achievable accuracy:", "",
          "| Property | groups with repeats | mean abs. deviation from group mean | within ±10 % of group mean |", "|---|---|---|---|"]
    for k, fl in m.get("noise_floor", {}).items():
        if fl.get("n_groups"):
            L.append(f"| {m['targets'][k]['spec']['label']} | {fl['n_groups']} | {f(fl['mean_abs_dev'])} {m['targets'][k]['spec']['unit']} | {fl['within_10pct_of_group_mean'] * 100:.0f} % |")
    L += ["", "## Learner comparison (nested CV, unseen alloys)", ""]
    for k, t in m["targets"].items():
        L += [f"### {t['spec']['label']}", ""]
        if t["spec"]["kind"] == "regression":
            L += ["| Learner | MAE | RMSE | R² | within ±20 % | time (s) |", "|---|---|---|---|---|---|"]
            for n, c in t["candidates"].items():
                mm = c["metrics"]
                L.append(f"| {n}{' **(selected)**' if n == t['selected'] else ''} | {f(mm['mae'])} | {f(mm['rmse'])} | {f(mm['r2'], 3)} | {mm['within_20pct'] * 100:.0f} % | {c['seconds']:.0f} |")
            L += ["", "Validation-scheme comparison for the selected configuration:", "", "| Split | MAE | R² |", "|---|---|---|"]
            for s, lab in [("composition_grouped_nested", "unseen alloys (nested)"), ("publication_grouped", "unseen papers"),
                           ("system_grouped", "unseen alloy systems"), ("random_kfold_leaky", "random K-fold (leaky, contrast only)")]:
                vv = t["validation"][s]
                L.append(f"| {lab} | {f(vv['mae'])} | {f(vv['r2'], 3)} |")
        else:
            L += ["| Learner | balanced acc. | accuracy | macro F1 |", "|---|---|---|---|"]
            for n, c in t["candidates"].items():
                mm = c["metrics"]
                L.append(f"| {n}{' **(selected)**' if n == t['selected'] else ''} | {mm['balanced_accuracy']:.3f} | {mm['accuracy']:.3f} | {mm['macro_f1']:.3f} |")
        if k in imp:
            L += ["", "Top features by mean |SHAP|: " + ", ".join(f"{a} ({b:.3g})" for a, b in list(imp[k].items())[:8]), ""]
    L += ["", "## Notes", "",
          "* XGBoost, LightGBM and CatBoost are supported by `hea/ml/models.py` and are included automatically when installed "
          "(`pip install -r requirements-optional.txt`). They were **not** available in the environment that produced this report, so they do not appear above.",
          "* SHAP values were computed with the built-in Monte-Carlo permutation estimator; with the `shap` package installed, TreeSHAP is used automatically.",
          "* Retrain with `python scripts/train_models.py` after adding data; this report is regenerated automatically."]
    DOCS.mkdir(exist_ok=True)
    (DOCS / "MODEL_REPORT.md").write_text("\n".join(L) + "\n")
    print("wrote", DOCS / "MODEL_REPORT.md")


if __name__ == "__main__":
    main()
