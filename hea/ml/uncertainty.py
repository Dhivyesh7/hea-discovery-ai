"""Uncertainty estimation: ensemble spread + normalised split-conformal calibration.

sigma(x) is the standard deviation of per-tree predictions of an Extra-Trees "difficulty" model.
Out-of-fold residuals r from composition-grouped cross-validation are turned into normalised scores
s = |r| / (sigma + beta), with beta = median(sigma). For a miscoverage level a the interval is
    y_hat +/- q_a * (sigma(x) + beta),   q_a = the ceil((n+1)(1-a))/n empirical quantile of s.
Intervals are computed in the (possibly log-) transformed target space and mapped back.
The empirical coverage on held-out alloy groups is measured with repeated group-wise splits.
"""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import ExtraTreesRegressor

LEVELS = (0.68, 0.90, 0.95)


def make_sigma_model(seed: int = 0) -> ExtraTreesRegressor:
    return ExtraTreesRegressor(n_estimators=200, min_samples_leaf=3, max_features=0.5, random_state=seed, n_jobs=-1)


def tree_std(model, X) -> np.ndarray:
    X = np.asarray(X, float)
    preds = np.stack([t.predict(X) for t in model.estimators_])
    return preds.std(axis=0)


def conformal_quantile(scores: np.ndarray, level: float) -> float:
    n = len(scores)
    k = min(n, int(np.ceil((n + 1) * level)))
    return float(np.sort(scores)[k - 1])


def calibrate(resid: np.ndarray, sigma: np.ndarray) -> dict:
    beta = float(np.median(sigma))
    s = np.abs(resid) / (sigma + beta)
    return {"beta": beta, "q": {str(l): conformal_quantile(s, l) for l in LEVELS}}


def coverage_check(resid, sigma, groups, n_rep: int = 30, seed: int = 0) -> dict:
    """Calibrate on a random half of alloy groups, measure coverage on the other half."""
    rng = np.random.default_rng(seed)
    ug = np.unique(groups)
    res = {str(l): [] for l in LEVELS}
    width = {str(l): [] for l in LEVELS}
    for _ in range(n_rep):
        cal_g = set(rng.choice(ug, size=len(ug) // 2, replace=False))
        m = np.array([g in cal_g for g in groups])
        cal = calibrate(resid[m], sigma[m])
        for l in LEVELS:
            q = cal["q"][str(l)]
            half = q * (sigma[~m] + cal["beta"])
            res[str(l)].append(float(np.mean(np.abs(resid[~m]) <= half)))
            width[str(l)].append(float(np.median(2 * half)))
    return {l: {"mean": float(np.mean(v)), "std": float(np.std(v)), "median_width_transformed": float(np.mean(width[l]))}
            for l, v in res.items()}


def interval(pred_t: np.ndarray, sigma: np.ndarray, cal: dict, level: float):
    q = cal["q"][str(level)]
    half = q * (sigma + cal["beta"])
    return pred_t - half, pred_t + half
