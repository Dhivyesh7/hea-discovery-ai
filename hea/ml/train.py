"""Model training with leakage-aware validation.

For every target:
  1. Nested cross-validation for *every* candidate learner:
       outer loop  - GroupKFold(5) on alloy composition (no alloy appears in both train and test),
       inner loop  - RandomizedSearchCV with GroupKFold(3) on composition inside the outer training folds.
     The outer out-of-fold (OOF) predictions give an unbiased estimate of performance on *new alloys*.
  2. The learner with the lowest nested-CV MAE is selected; its hyper-parameters are re-tuned on all data
     and the final model is refitted on all data.
  3. The selected configuration is additionally evaluated with publication-grouped, alloy-system-grouped
     and (for contrast only) random K-fold CV, to show how much optimistic splits inflate scores.
  4. Uncertainty: an Extra-Trees sigma model + normalised conformal calibration on the nested OOF residuals,
     with coverage verified on held-out halves of the alloy groups.
"""
from __future__ import annotations

import json
import time
import warnings
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.model_selection import GroupKFold, KFold, RandomizedSearchCV

from ..descriptors import to_matrix
from ..paths import MODELS
from . import dataset as DS
from . import uncertainty as U
from .applicability import Domain
from .evaluate import classification_metrics, regression_metrics
from .features import comps_from_json
from .models import classifiers, regressors
from .targets import TARGETS, TargetSpec

warnings.filterwarnings("ignore", category=UserWarning)


def _outer_splits(groups, n_splits, seed):
    return list(GroupKFold(n_splits=n_splits, shuffle=True, random_state=seed).split(np.zeros(len(groups)), groups=groups))


def _search(est, space, n_iter, inner, seed, scoring):
    return RandomizedSearchCV(clone(est), space, n_iter=n_iter, cv=inner, scoring=scoring,
                              random_state=seed, n_jobs=1, refit=True, error_score="raise")


def nested_cv(spec: TargetSpec, X: pd.DataFrame, y, groups, candidates: dict, n_outer=5, n_inner=3, n_iter=8, seed=0,
              log=print) -> dict:
    is_clf = spec.kind == "classification"
    splits = _outer_splits(groups, n_outer, seed)
    scoring = "balanced_accuracy" if is_clf else "neg_mean_absolute_error"
    y_fit = y if is_clf else DS.transform(spec, y)
    out = {}
    for name, (est, space) in candidates.items():
        t0 = time.time()
        if is_clf:
            oof = np.zeros((len(y), len(spec.classes)))
        else:
            oof = np.zeros(len(y))
        params = []
        for k, (tr, te) in enumerate(splits):
            inner = list(GroupKFold(n_splits=n_inner, shuffle=True, random_state=seed + k)
                         .split(X.iloc[tr], groups=groups[tr]))
            s = _search(est, space, n_iter, inner, seed + k, scoring)
            s.fit(X.iloc[tr], y_fit[tr])
            params.append({p: (float(v) if isinstance(v, (np.floating, float)) else v) for p, v in s.best_params_.items()})
            if is_clf:
                proba = s.predict_proba(X.iloc[te])
                cls = list(s.classes_)
                oof[np.ix_(te, [list(spec.classes).index(c) for c in cls])] = proba
            else:
                oof[te] = DS.inverse(spec, s.predict(X.iloc[te]))
        if is_clf:
            m = classification_metrics(y, oof, spec.classes)
            log(f"  {name:24s} bal.acc={m['balanced_accuracy']:.3f} acc={m['accuracy']:.3f} ({time.time() - t0:.0f}s)")
        else:
            m = regression_metrics(y, oof, spec.abs_tolerance)
            log(f"  {name:24s} MAE={m['mae']:.2f} RMSE={m['rmse']:.2f} R2={m['r2']:.3f} ({time.time() - t0:.0f}s)")
        out[name] = {"metrics": m, "oof": oof, "fold_params": params, "seconds": round(time.time() - t0, 1)}
    return out


def _cv_fixed(spec, model, X, y, groups, n_splits, seed, kind):
    """CV of a fixed configuration under a given grouping (or random KFold when groups is None)."""
    is_clf = spec.kind == "classification"
    if groups is None:
        splits = list(KFold(n_splits=n_splits, shuffle=True, random_state=seed).split(X))
    else:
        n_splits = min(n_splits, len(np.unique(groups)))
        splits = _outer_splits(groups, n_splits, seed)
    y_fit = y if is_clf else DS.transform(spec, y)
    oof = np.zeros((len(y), len(spec.classes))) if is_clf else np.zeros(len(y))
    for tr, te in splits:
        m = clone(model).fit(X.iloc[tr], y_fit[tr])
        if is_clf:
            proba = m.predict_proba(X.iloc[te])
            oof[np.ix_(te, [list(spec.classes).index(c) for c in m.classes_])] = proba
        else:
            oof[te] = DS.inverse(spec, m.predict(X.iloc[te]))
    if is_clf:
        return classification_metrics(y, oof, spec.classes)
    return regression_metrics(y, oof, spec.abs_tolerance)


def _oof_sigma(spec, X, y, groups, n_outer, seed):
    sig = np.zeros(len(y))
    yt = DS.transform(spec, y)
    for tr, te in _outer_splits(groups, n_outer, seed):
        sm = U.make_sigma_model(seed).fit(X.iloc[tr].to_numpy(float), yt[tr])
        sig[te] = U.tree_std(sm, X.iloc[te].to_numpy(float))
    return sig


def _fallback_without_calphad(spec, final, X, y, gc, seed) -> tuple[dict, dict]:
    """Same learner and settings without the CALPHAD columns, with its own out-of-fold uncertainty calibration.
    Used for alloys whose CALPHAD values are unavailable (outside pre-computed data with pycalphad not installed)."""
    from ..calphad import FEATURES as CAL_FEATURES
    Xb = X[[c for c in X.columns if c not in CAL_FEATURES]]
    yt = DS.transform(spec, y)
    oof = np.zeros(len(y))
    for tr, te in _outer_splits(gc, 5, seed):
        oof[te] = clone(final).fit(Xb.iloc[tr], yt[tr]).predict(Xb.iloc[te])
    sig = _oof_sigma(spec, Xb, y, gc, 5, seed)
    cal = U.calibrate(yt - oof, sig)
    fb = {"feature_names": list(Xb.columns), "model": clone(final).fit(Xb, yt),
          "sigma_model": U.make_sigma_model(seed).fit(Xb.to_numpy(float), yt), "calibration": cal}
    return fb, regression_metrics(y, DS.inverse(spec, oof), spec.abs_tolerance)


def vec_rule_baseline(d: pd.DataFrame, X: pd.DataFrame, spec: TargetSpec) -> dict:
    vec = X["vec_mean"].to_numpy()
    pred = np.where(vec >= 8.0, "FCC", np.where(vec < 6.87, "BCC", "FCC+BCC"))
    proba = np.stack([(pred == c).astype(float) for c in spec.classes], axis=1)
    m = classification_metrics(d.phase_class.to_numpy(), proba, spec.classes)
    m.pop("log_loss", None)
    return m


def train_target(key: str, vocab: list[str], fast=False, n_iter=8, seed=0, log=print) -> dict:
    spec = TARGETS[key]
    X, y, groups, d = DS.xy(spec, vocab)
    gc = groups["composition"]
    log(f"[{key}] {len(y)} records, {len(np.unique(gc))} alloys, {d.doi.nunique()} DOIs, {X.shape[1]} features")
    is_clf = spec.kind == "classification"
    cands = classifiers(seed, fast) if is_clf else regressors(seed, fast)
    nested = nested_cv(spec, X, y, gc, cands, n_iter=n_iter, seed=seed, log=log)

    if is_clf:
        best = max(nested, key=lambda n: nested[n]["metrics"]["balanced_accuracy"])
    else:
        # Among learners within 1 % of the best nested MAE, prefer averaging tree ensembles: their predictions stay
        # inside the range of measured values, whereas boosted models can extrapolate to unphysical values.
        best_mae = min(v["metrics"]["mae"] for v in nested.values())
        near = [n for n in nested if nested[n]["metrics"]["mae"] <= best_mae * 1.01]
        pref = ["extra_trees", "random_forest"]
        bounded = [n for n in pref if n in near]
        best = bounded[0] if bounded else min(near, key=lambda n: nested[n]["metrics"]["mae"])
    est, space = cands[best]
    y_fit = y if is_clf else DS.transform(spec, y)
    final_search = _search(est, space, n_iter, list(GroupKFold(5, shuffle=True, random_state=seed).split(X, groups=gc)), seed,
                           "balanced_accuracy" if is_clf else "neg_mean_absolute_error")
    final_search.fit(X, y_fit)
    final = final_search.best_estimator_
    log(f"  -> selected {best} {final_search.best_params_}")

    schemes = {
        "composition_grouped_nested": nested[best]["metrics"],
        "publication_grouped": _cv_fixed(spec, final, X, y, groups["publication"], 5, seed, "pub"),
        "system_grouped": _cv_fixed(spec, final, X, y, groups["system"], 5, seed, "sys"),
        "random_kfold_leaky": _cv_fixed(spec, final, X, y, None, 5, seed, "rnd"),
    }

    C_train = to_matrix(comps_from_json(d.drop_duplicates("comp_key").composition_json))
    domain = Domain(C_train, list(d.drop_duplicates("comp_key").comp_key))

    result = {
        "key": key, "spec": spec.__dict__ | {"classes": list(spec.classes), "rel_tolerances": list(spec.rel_tolerances)},
        "n_records": int(len(y)), "n_alloys": int(len(np.unique(gc))), "n_dois": int(d.doi.nunique()),
        "candidates": {n: {"metrics": v["metrics"], "fold_params": v["fold_params"], "seconds": v["seconds"]} for n, v in nested.items()},
        "selected": best, "final_params": {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in final_search.best_params_.items()},
        "validation": schemes,
    }
    oof_best = nested[best]["oof"]
    bundle = {"key": key, "spec": spec, "vocab": vocab, "feature_names": list(X.columns), "model": final,
              "algorithm": best, "domain": domain, "trained_at": datetime.now(timezone.utc).isoformat()}
    oof_df = d[["record_id", "comp_key", "doi", "processing_class", "test_temp_C"]].copy()

    if is_clf:
        result["vec_rule_baseline"] = vec_rule_baseline(d, X, spec)
        oof_df["y"] = y
        for i, c in enumerate(spec.classes):
            oof_df[f"p_{c}"] = oof_best[:, i]
        oof_df["pred"] = np.asarray(spec.classes)[oof_best.argmax(axis=1)]
    else:
        sigma_oof = _oof_sigma(spec, X, y, gc, 5, seed)
        resid_t = DS.transform(spec, y) - DS.transform(spec, np.clip(oof_best, -0.99, None) if spec.transform == "log1p" else oof_best)
        cal = U.calibrate(resid_t, sigma_oof)
        cov = U.coverage_check(resid_t, sigma_oof, gc, seed=seed)
        sigma_model = U.make_sigma_model(seed).fit(X.to_numpy(float), y_fit)
        bundle.update({"sigma_model": sigma_model, "calibration": cal})
        if DS.uses_calphad(spec):
            bundle["fallback"], result["fallback_without_calphad"] = _fallback_without_calphad(spec, final, X, y, gc, seed)
            log(f"  fallback without CALPHAD: MAE {result['fallback_without_calphad']['mae']:.2f}")
        result["uncertainty"] = {"calibration": cal, "heldout_group_coverage": cov}
        lo, hi = U.interval(DS.transform(spec, np.clip(oof_best, 0, None)), sigma_oof, cal, 0.90)
        oof_df["y"], oof_df["pred"] = y, oof_best
        oof_df["lo90"], oof_df["hi90"] = DS.inverse(spec, lo), DS.inverse(spec, hi)
        oof_df["sigma_t"] = sigma_oof
        if hasattr(final, "feature_importances_"):
            imp = pd.Series(final.feature_importances_, index=X.columns).sort_values(ascending=False)
            result["impurity_importance_top"] = {k: float(v) for k, v in imp.head(20).items()}
    bundle["metrics"] = result
    MODELS.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODELS / f"{key}.joblib", compress=3)
    oof_df.to_csv(MODELS / f"oof_{key}.csv", index=False)
    return result


def train_all(keys=None, fast=False, n_iter=8, seed=0, log=print) -> dict:
    vocab = DS.element_vocab()
    keys = keys or list(TARGETS)
    MODELS.mkdir(parents=True, exist_ok=True)
    path = MODELS / "metrics.json"
    allm = json.loads(path.read_text()) if path.exists() else {"targets": {}}
    allm.update({"vocab": vocab, "trained_at": datetime.now(timezone.utc).isoformat(), "fast_mode": fast, "n_iter": n_iter,
                 "seed": seed})
    for k in keys:
        t0 = time.time()
        allm["targets"][k] = train_target(k, vocab, fast=fast, n_iter=n_iter, seed=seed, log=log)
        allm["targets"][k]["train_seconds"] = round(time.time() - t0, 1)
        path.write_text(json.dumps(allm, indent=2, default=str))
    return allm
