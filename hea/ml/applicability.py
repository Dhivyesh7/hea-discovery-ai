"""Applicability-domain (AD) assessment for a trained property model.

Three complementary checks:
 1. Element coverage - every element >= 1 at.% must occur in the training alloys of this property,
    and its fraction should not exceed the largest training fraction by more than 5 at.%.
 2. Composition distance - L1/2 distance to the nearest *measured* alloy (= fraction of atoms that would
    have to change), compared with leave-one-out nearest-neighbour distances among training alloys.
 3. Descriptor distance - mean distance to the 5 nearest training alloys in standardised descriptor space,
    compared with the training leave-one-out distribution (90th / 99th percentile thresholds).
"""
from __future__ import annotations

import numpy as np
from sklearn.neighbors import NearestNeighbors

from ..descriptors import DESCRIPTOR_NAMES, compute_matrix, element_space

K = 5


class Domain:
    def __init__(self, C_train: np.ndarray, keys: list[str]):
        self.C = np.asarray(C_train, float)
        self.keys = list(keys)
        self.space = element_space()
        D = compute_matrix(self.C)[DESCRIPTOR_NAMES].to_numpy()
        self.mu = D.mean(axis=0)
        self.sd = D.std(axis=0) + 1e-9
        self.Dz = (D - self.mu) / self.sd
        self.max_frac = self.C.max(axis=0)
        self.present = (self.C >= 0.01).any(axis=0)
        self.nn_desc = NearestNeighbors(n_neighbors=min(K + 1, len(self.C))).fit(self.Dz)
        self.nn_comp = NearestNeighbors(n_neighbors=min(K + 1, len(self.C)), metric="manhattan").fit(self.C)
        dd, _ = self.nn_desc.kneighbors(self.Dz)
        dc, _ = self.nn_comp.kneighbors(self.C)
        loo_desc = dd[:, 1:].mean(axis=1)
        loo_comp = dc[:, 1] / 2.0
        self.thr = {
            "desc_p90": float(np.quantile(loo_desc, 0.90)), "desc_p99": float(np.quantile(loo_desc, 0.99)),
            "comp_p90": float(np.quantile(loo_comp, 0.90)), "comp_p99": float(np.quantile(loo_comp, 0.99)),
        }

    def assess(self, C_query: np.ndarray, detail: bool = True) -> list[dict]:
        Cq = np.atleast_2d(np.asarray(C_query, float))
        Dq = (compute_matrix(Cq)[DESCRIPTOR_NAMES].to_numpy() - self.mu) / self.sd
        dd, _ = self.nn_desc.kneighbors(Dq, n_neighbors=min(K, len(self.C)))
        dc, ic = self.nn_comp.kneighbors(Cq, n_neighbors=min(5, len(self.C)))
        out = []
        for n in range(len(Cq)):
            desc_d = float(dd[n].mean())
            comp_d = float(dc[n, 0] / 2.0)
            unseen = [self.space[i] for i in np.where((Cq[n] >= 0.01) & ~self.present)[0]]
            beyond = [self.space[i] for i in np.where(Cq[n] > self.max_frac + 0.05)[0] if self.present[i]]
            reasons = []
            status = "in-domain"
            if unseen:
                status = "out-of-domain"
                reasons.append(f"Element(s) never measured for this property: {', '.join(unseen)}")
            if desc_d > self.thr["desc_p99"]:
                status = "out-of-domain"
                reasons.append("Descriptor values are far from all training alloys (beyond 99th percentile).")
            elif desc_d > self.thr["desc_p90"] and status == "in-domain":
                status = "borderline"
                reasons.append("Descriptor values are at the edge of the training data (90–99th percentile).")
            if comp_d > max(0.40, self.thr["comp_p99"]):
                status = "out-of-domain"
                reasons.append(f"Nearest measured alloy differs by {comp_d * 100:.0f} at.%.")
            elif comp_d > max(0.15, self.thr["comp_p90"]) and status == "in-domain":
                status = "borderline"
                reasons.append(f"Nearest measured alloy differs by {comp_d * 100:.0f} at.%.")
            if beyond and status == "in-domain":
                status = "borderline"
            if beyond:
                reasons.append(f"Fraction exceeds the training range by >5 at.% for: {', '.join(beyond)}")
            # 0..1 score, 1 = deep inside the data cloud
            score = float(np.clip(1.0 - 0.5 * desc_d / self.thr["desc_p99"] - 0.5 * comp_d / max(0.4, self.thr["comp_p99"]), 0, 1))
            r = {"status": status, "score": round(score, 3), "descriptor_distance": round(desc_d, 3),
                 "composition_distance_atpct": round(comp_d * 100, 1), "reasons": reasons}
            if detail:
                r["nearest_training_keys"] = [self.keys[i] for i in ic[n]]
                r["nearest_training_distances_atpct"] = [round(float(x) / 2 * 100, 1) for x in dc[n]]
            out.append(r)
        return out
