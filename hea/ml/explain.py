"""SHAP explanations.

If the `shap` package is installed and the model is a supported tree ensemble, exact TreeSHAP
(interventional, with the same background set) is used. Otherwise a model-agnostic Monte-Carlo
permutation estimator of interventional Shapley values is used (antithetic permutations, Strumbelj &
Kononenko 2014). Both satisfy local accuracy: base_value + sum(phi) = f(x) (exactly for the permutation
estimator, because every sampled permutation telescopes).

Features are grouped into interpretable "players": one player per element fraction present in the alloy,
one for all remaining element-fraction columns, one per physical descriptor, one for the processing route
and one for the test temperature.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..descriptors import DESCRIPTOR_INFO, DESCRIPTOR_NAMES


def player_groups(feature_names: list[str], x_row: np.ndarray) -> list[tuple[str, list[int]]]:
    groups: list[tuple[str, list[int]]] = []
    other: list[int] = []
    proc: list[int] = []
    cal: list[int] = []
    pgroups: dict[str, list[int]] = {}
    for j, f in enumerate(feature_names):
        if f.startswith("p_"):
            pgroups.setdefault(_proc_group(f), []).append(j)
            continue
        if f.startswith("x_") and f != "x_other":
            if x_row[j] > 0:
                groups.append((f"{f[2:]} content", [j]))
            else:
                other.append(j)
        elif f == "x_other":
            other.append(j)
        elif f.startswith("proc_"):
            proc.append(j)
        elif f.startswith("cal_"):
            cal.append(j)
        elif f == "test_temp_C":
            groups.append(("Test temperature", [j]))
        elif f in DESCRIPTOR_INFO:
            groups.append((DESCRIPTOR_INFO[f][0], [j]))
        else:
            groups.append((f, [j]))
    if other:
        groups.append(("Elements not in this alloy", other))
    if cal:
        groups.append(("CALPHAD equilibrium phases", cal))
    route = proc + pgroups.pop("Production route", [])
    if route:
        groups.append(("Production route", route))
    for name, idx in pgroups.items():
        groups.append((name, idx))
    return groups


def _proc_group(f: str) -> str:
    if f.startswith("p_grain"):
        return "Grain size"
    if f in ("p_hot_worked", "p_cold_worked", "p_deformed", "p_cold_reduction_pct", "p_cr_known"):
        return "Hot/cold working"
    if f in ("p_homogenized", "p_hom_T_C", "p_hom_known"):
        return "Homogenisation"
    if f in ("p_annealed", "p_anneal_T_C", "p_anneal_t_log10_h", "p_anneal_known"):
        return "Annealing"
    if f in ("p_aged", "p_hip"):
        return "Ageing / HIP"
    if f in ("p_quenched", "p_slow_cooled"):
        return "Cooling rate"
    return "Production route"


def permutation_shap(predict, x: np.ndarray, background: np.ndarray, groups: list[list[int]], n_perm: int = 24,
                     seed: int = 0) -> tuple[np.ndarray, float]:
    rng = np.random.default_rng(seed)
    P = len(groups)
    d = x.shape[0]
    B = background.shape[0]
    perms = []
    for _ in range(max(1, n_perm // 2)):
        p = rng.permutation(P)
        perms += [p, p[::-1]]
    batches = []
    for p in perms:
        M = np.zeros((P + 1, d), bool)
        for k in range(1, P + 1):
            M[k] = M[k - 1]
            M[k, groups[p[k - 1]]] = True
        Z = np.where(M[:, None, :], x[None, None, :], background[None, :, :])
        batches.append(Z.reshape(-1, d))
    preds = np.asarray(predict(np.concatenate(batches))).reshape(len(perms), P + 1, B).mean(axis=2)
    phi = np.zeros(P)
    for i, p in enumerate(perms):
        phi[p] += np.diff(preds[i])
    phi /= len(perms)
    base = float(preds[:, 0].mean())
    return phi, base


def _try_tree_shap(model, background, X1):
    try:
        import shap  # noqa: F401
        explainer = shap.TreeExplainer(model, data=background, feature_perturbation="interventional")
        return np.asarray(explainer.shap_values(X1))[0], float(np.asarray(explainer.expected_value).ravel()[0])
    except Exception:
        return None


def explain(model, feature_names: list[str], x_df: pd.DataFrame, background: pd.DataFrame, inverse=None,
            n_perm: int = 24, seed: int = 0, top: int = 12) -> dict:
    """Explain one prediction. `inverse` maps model output to physical units (e.g. expm1)."""
    x = x_df.to_numpy(float)[0]
    bg = background.to_numpy(float)
    groups = player_groups(feature_names, x)
    method = "permutation (Monte-Carlo interventional SHAP)"

    def f(Z):
        out = model.predict(Z if not hasattr(model, "feature_names_in_") else pd.DataFrame(Z, columns=feature_names))
        return inverse(out) if inverse else out

    tree = None if inverse else _try_tree_shap(model, bg, x_df.to_numpy(float))
    if tree is not None:
        sv, base = tree
        phi = np.array([sv[idx].sum() for _, idx in groups])
        method = "TreeSHAP (shap package, interventional)"
    else:
        phi, base = permutation_shap(f, x, bg, [g for _, g in groups], n_perm=n_perm, seed=seed)
    fx = float(f(x[None, :])[0])
    rows = []
    for (name, idx), v in zip(groups, phi):
        fname = feature_names[idx[0]]
        val = None
        if len(idx) == 1:
            val = float(x[idx[0]])
            if fname.startswith("x_"):
                val = round(val * 100, 2)
        desc = DESCRIPTOR_INFO.get(fname, ("", "", ""))
        rows.append({"feature": name, "column": fname if len(idx) == 1 else None, "value": val,
                     "unit": "at.%" if fname.startswith("x_") and len(idx) == 1 else desc[1],
                     "shap": float(v), "note": desc[2]})
    rows.sort(key=lambda r: -abs(r["shap"]))
    shown = rows[:top]
    rest = float(sum(r["shap"] for r in rows[top:]))
    return {"method": method, "base_value": base, "prediction": fx, "contributions": shown,
            "rest": rest, "n_players": len(rows), "check_sum": base + float(phi.sum())}


def global_importance(model, feature_names, X: pd.DataFrame, background: pd.DataFrame, inverse=None, n=40, seed=0):
    """Mean |SHAP| over a sample of training alloys (grouped descriptors; element columns kept separate)."""
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(X), size=min(n, len(X)), replace=False)
    acc: dict[str, list[float]] = {}
    for i in idx:
        e = explain(model, feature_names, X.iloc[[i]], background, inverse=inverse, n_perm=8, seed=seed, top=10 ** 6)
        for r in e["contributions"]:
            acc.setdefault(r["feature"], []).append(abs(r["shap"]))
    out = {k: float(np.sum(v) / len(idx)) for k, v in acc.items()}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


__all__ = ["explain", "global_importance", "permutation_shap", "player_groups", "DESCRIPTOR_NAMES"]
