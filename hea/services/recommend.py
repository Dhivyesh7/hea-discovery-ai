"""Experimental Recommendation Assistant (active-learning style).

Which composition should be synthesised next? We generate a candidate pool around the user's element
palette (random Dirichlet samples, perturbations of measured alloys in that palette and, optionally,
inverse-design results), then score each candidate with an upper-confidence-bound acquisition:

    utility(x)   = normalised predicted value of the chosen objective property
    uncertainty  = normalised calibrated sigma (68 % half-width, transformed space)
    UCB(x)       = utility + kappa * uncertainty
    score(x)     = UCB(x) * w_domain(x)

w_domain keeps candidates in the region where the models still carry information (penalising far
extrapolation) while the uncertainty term rewards gaps in the data - the classic exploration/exploitation
trade-off of Bayesian optimisation. Picks are diversified (>= 6 at.% apart, at most two per element set).
"""
from __future__ import annotations

import json

import numpy as np

from ..composition import comp_key, pretty
from ..descriptors import element_space, to_matrix
from ..ml.targets import TARGETS


def _pool(P, elements: list[str], n_random: int, rng, n_min=3, n_max=6) -> np.ndarray:
    space = element_space()
    idx = [space.index(e) for e in elements]
    rows = []
    for _ in range(n_random):
        k = rng.integers(n_min, min(n_max, len(elements)) + 1)
        chosen = rng.choice(len(elements), size=k, replace=False)
        w = rng.dirichlet(np.ones(k) * 2.0)
        w = np.clip(w, 0.05, 0.4)
        w = w / w.sum()
        c = np.zeros(len(space))
        c[np.array(idx)[chosen]] = w
        rows.append(c)
    # perturbations of measured alloys made only of palette elements
    meas = P.meas.drop_duplicates("comp_key")
    pal = set(elements)
    for s in meas.composition_json:
        comp = json.loads(s)
        if set(comp) <= pal and len(comp) >= n_min:
            base = to_matrix([comp])[0]
            for _ in range(4):
                c = base.copy()
                act = np.where(c > 0)[0]
                c[act] = np.clip(c[act] + rng.normal(0, 0.05, len(act)), 0.03, None)
                if rng.random() < 0.3:
                    inact = [i for i in idx if c[i] == 0]
                    if inact:
                        c[rng.choice(inact)] = rng.uniform(0.03, 0.15)
                rows.append(c / c.sum())
    C = np.array(rows)
    C = np.round(C / 0.005) * 0.005
    C = C / C.sum(axis=1, keepdims=True)
    _, u = np.unique(np.round(C * 200).astype(int), axis=0, return_index=True)
    return C[np.sort(u)]


def _lab(key: str) -> str:
    lab = TARGETS[key].label
    return lab if lab.startswith("Vickers") else lab[0].lower() + lab[1:]


def recommend(P, elements: list[str], objective: str = "hardness", secondary: str | None = None, kappa: float = 1.5,
              processing: str = "CAST", temperature_C: float = 25.0, n: int = 6, n_random: int = 1500, seed: int = 0,
              extra: np.ndarray | None = None) -> dict:
    rng = np.random.default_rng(seed)
    C = _pool(P, elements, n_random, rng)
    if extra is not None and len(extra):
        C = np.vstack([C, extra])
    targets = [objective] + ([secondary] if secondary else [])
    pr = P.predict_matrix(C, processing, temperature_C, targets=targets + (["phase"] if "phase" in P.bundles else []))
    m = pr[objective]
    mu = m["mean"]
    half = m["mean"] - m["lo68"]
    util = (mu - mu.min()) / (np.ptp(mu) or 1)
    unc = half / (np.quantile(half, 0.95) or 1)
    unc = np.clip(unc, 0, 1.5)
    if secondary:
        s = pr[secondary]["mean"]
        util = 0.5 * util + 0.5 * (s - s.min()) / (np.ptp(s) or 1)
    ad = P.bundles[objective]["domain"].assess(C, detail=False)
    dom = np.array([a["score"] for a in ad])
    status = [a["status"] for a in ad]
    comp_dist = np.array([a["composition_distance_atpct"] for a in ad])
    w_dom = np.where(np.array(status) == "out-of-domain", 0.25, 0.6 + 0.4 * dom)
    ucb = util + kappa * unc
    score = ucb * w_dom
    order = np.argsort(-score)
    picked: list[int] = []
    per_system: dict[tuple, int] = {}
    for i in order:
        sysk = tuple(np.where(C[i] > 0)[0])
        if per_system.get(sysk, 0) >= 2:
            continue
        if all(np.abs(C[i] - C[j]).sum() / 2 >= 0.06 for j in picked):
            picked.append(i)
            per_system[sysk] = per_system.get(sysk, 0) + 1
        if len(picked) >= n:
            break
    space = element_space()
    meas_C = P._all_alloys()["C"]
    out = []
    for r, i in enumerate(picked):
        comp = {space[j]: float(C[i, j]) for j in np.where(C[i] > 0)[0]}
        dist_all = np.abs(meas_C - C[i][None, :]).sum(axis=1) / 2
        near5 = int((dist_all <= 0.05).sum())
        near10 = int((dist_all <= 0.10).sum())
        nearest = P.similar(C[i], k=2)
        preds = {}
        for t in targets:
            pt = pr[t]
            preds[t] = {"label": TARGETS[t].label, "unit": TARGETS[t].unit, "value": float(pt["mean"][i]),
                        "interval90": [float(pt["lo90"][i]), float(pt["hi90"][i])],
                        "relative_halfwidth90": float((pt["hi90"][i] - pt["lo90"][i]) / 2 / max(pt["mean"][i], 1e-9))}
        ph = None
        if "phase" in pr:
            pp = pr["phase"]["proba"][i]
            ph = {"classes": pr["phase"]["classes"], "proba": [float(v) for v in pp],
                  "entropy": float(-(pp * np.log(np.clip(pp, 1e-9, 1))).sum() / np.log(len(pp)))}
        why = []
        if util[i] >= 0.7:
            why.append(f"High predicted {_lab(objective)} ({mu[i]:.0f} {TARGETS[objective].unit}) - potential performer (exploitation).")
        if unc[i] >= 0.6:
            why.append("Large model uncertainty here - a measurement would be highly informative (exploration).")
        if near5 == 0:
            why.append(f"No measured alloy within 5 at.%; nearest is {nearest[0]['formula']} ({nearest[0]['distance_atpct']} at.% away).")
        if ph and ph["entropy"] > 0.6:
            why.append("Phase prediction is ambiguous - characterising the microstructure would resolve a phase-boundary question.")
        if not why:
            why.append("Balanced combination of predicted performance and uncertainty.")
        verify = sorted(preds, key=lambda t: -preds[t]["relative_halfwidth90"])
        out.append({
            "rank": r + 1, "composition": {k: round(v * 100, 1) for k, v in comp.items()}, "formula": pretty(comp),
            "comp_key": comp_key(comp), "predictions": preds, "phase": ph,
            "acquisition": {"utility": float(util[i]), "uncertainty": float(unc[i]), "domain_weight": float(w_dom[i]),
                            "score": float(score[i])},
            "domain_status": status[i], "nearest_distance_atpct": float(comp_dist[i]),
            "literature": {"alloys_within_5atpct": near5, "alloys_within_10atpct": near10,
                           "representation": "well represented" if near5 >= 3 else "sparsely represented" if near10 >= 1 else "not represented",
                           "nearest": nearest},
            "why": why,
            "verify": [f"{preds[t]['label']} (±{preds[t]['relative_halfwidth90'] * 100:.0f}% at 90%)" for t in verify]
                      + (["Phase constitution (XRD, SEM/EDS)"] if ph else []),
            "information_gain": ("Constrains the model in an under-sampled region of the " + "-".join(sorted(comp)) +
                                 " system; expected to narrow nearby prediction intervals and test whether the predicted trend holds."),
            "evidence": "hypothetical",
        })
    return {"recommendations": out, "pool_size": int(len(C)), "objective": objective, "secondary": secondary, "kappa": kappa,
            "method": "Upper-confidence-bound acquisition on calibrated ML uncertainty with applicability-domain weighting"}
