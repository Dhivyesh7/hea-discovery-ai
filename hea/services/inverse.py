"""AI-powered inverse alloy design with a constrained, uncertainty-aware NSGA-II.

Decision variables  : atomic fractions of a user-chosen element palette (with per-element bounds and a
                      minimum/maximum number of principal elements), repaired to valid compositions on a
                      0.5 at.% grid.
Objectives (max)    : user-selected properties evaluated at a pessimistic quantile (mean - kappa * 68% lower
                      half-width, default kappa = 1), plus an applicability-domain score so that candidates
                      stay where the models have data.
Constraints         : property thresholds (e.g. YS >= 800 MPa) handled with Deb's constraint-domination
                      rule on the predicted mean; the probability that ALL thresholds are met is estimated
                      from the calibrated intervals and used for the final ranking.
Ranking             : P(all constraints) x domain score x (1 + small bonus for objective values); diversity is
                      enforced by requiring >= 5 at.% composition distance and at most 3 candidates per element set.
Every candidate is labelled 'hypothetical' unless the exact composition already exists in the dataset.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from math import erf, sqrt

import numpy as np

from ..composition import comp_key, pretty
from ..descriptors import compute_matrix, element_space
from ..ml.targets import TARGETS

GRID = 0.005


@dataclass
class Requirement:
    prop: str                      # hardness | ys_T | uts_T | elongation_T | ys_C | phase:<class>
    op: str = ">="                 # ">=", "<=", "max", "min"
    value: float | None = None


@dataclass
class DesignProblem:
    elements: list[str]
    requirements: list[Requirement]
    min_frac: dict[str, float] = field(default_factory=dict)   # at.% fractions 0..1
    max_frac: dict[str, float] = field(default_factory=dict)
    n_min: int = 4
    n_max: int = 6
    processing: object = "CAST"   # class, preset key or detailed processing dict
    temperature_C: float = 25.0
    pareto: tuple[str, str] = ("ys_T", "elongation_T")
    kappa: float = 1.0
    pop_size: int = 80
    generations: int = 40
    seed: int = 0
    n_results: int = 10
    max_density: float | None = None


def _phi(z):
    return 0.5 * (1 + np.vectorize(erf)(np.asarray(z) / sqrt(2)))


class Designer:
    def __init__(self, predictor):
        self.P = predictor
        self.space = element_space()

    # ------------------------------------------------------------------ composition handling
    def _repair(self, G: np.ndarray, pb: DesignProblem, rng) -> np.ndarray:
        n_el = len(pb.elements)
        lo = np.array([pb.min_frac.get(e, 0.0) for e in pb.elements])
        hi = np.array([pb.max_frac.get(e, 0.35) for e in pb.elements])
        X = np.clip(G, 0, 1).copy()
        for i in range(len(X)):
            x = X[i]
            forced = lo > 0
            active = (x >= 0.05) | forced
            k = active.sum()
            if k < pb.n_min:
                cand = np.where(~active)[0]
                add = cand[np.argsort(-x[cand])][: pb.n_min - k]
                active[add] = True
                x[add] = np.maximum(x[add], 0.1 + 0.2 * rng.random(len(add)))
            elif k > pb.n_max:
                cand = np.where(active & ~forced)[0]
                drop = cand[np.argsort(x[cand])][: k - pb.n_max]
                active[drop] = False
            x = np.where(active, np.maximum(x, 1e-3), 0.0)
            for _ in range(30):  # iterative bound repair
                x = x / x.sum()
                x = np.where(active, np.clip(x, np.maximum(lo, 0.02), hi), 0.0)
                if abs(x.sum() - 1) < 1e-6:
                    break
            x = x / x.sum()
            x = np.round(x / GRID) * GRID
            j = np.argmax(x)
            x[j] += 1 - x.sum()
            X[i] = np.clip(x, 0, 1)
        return X

    def _to_space(self, X: np.ndarray, pb: DesignProblem) -> np.ndarray:
        C = np.zeros((len(X), len(self.space)))
        for j, e in enumerate(pb.elements):
            C[:, self.space.index(e)] = X[:, j]
        return C

    # ------------------------------------------------------------------ evaluation
    def evaluate(self, X: np.ndarray, pb: DesignProblem) -> dict:
        C = self._to_space(X, pb)
        props = {r.prop.split(":")[0] for r in pb.requirements} | set(pb.pareto)
        props = [p for p in props if p in self.P.bundles]
        pr = self.P.predict_matrix(C, pb.processing, pb.temperature_C, targets=props)
        dom = np.ones(len(X))
        doms = []
        for p in props:
            if TARGETS[p].kind == "regression":
                a = self.P.bundles[p]["domain"].assess(C, detail=False)
                doms.append(np.array([r["score"] for r in a]))
        if doms:
            dom = np.min(np.stack(doms), axis=0)
        desc = compute_matrix(C)
        return {"C": C, "pred": pr, "domain": dom, "desc": desc}

    def _objectives_constraints(self, ev: dict, pb: DesignProblem):
        objs = []
        for p in pb.pareto:
            if p in ev["pred"]:
                r = ev["pred"][p]
                objs.append(r["mean"] - pb.kappa * (r["mean"] - r["lo68"]))
        for r in pb.requirements:
            if r.op in ("max", "min") and r.prop not in pb.pareto and r.prop in ev["pred"]:
                m = ev["pred"][r.prop]
                v = m["mean"] - pb.kappa * (m["mean"] - m["lo68"]) if r.op == "max" else -(m["mean"] + pb.kappa * (m["hi68"] - m["mean"]))
                objs.append(v)
        objs.append(ev["domain"] * 100.0)
        F = np.stack(objs, axis=1)
        viol = np.zeros(len(F))
        probs = np.ones(len(F))
        for r in pb.requirements:
            if r.prop.startswith("phase:"):
                cls = r.prop.split(":", 1)[1]
                ph = ev["pred"].get("phase")
                if ph is None:
                    continue
                p = ph["proba"][:, ph["classes"].index(cls)]
                viol += np.maximum(0, 0.5 - p)
                probs *= p
                continue
            if r.op not in (">=", "<=") or r.value is None or r.prop not in ev["pred"]:
                continue
            m = ev["pred"][r.prop]
            scale = max(abs(r.value), 1e-9)
            if r.op == ">=":
                viol += np.maximum(0, (r.value - m["mean"]) / scale)
                sd = np.maximum(m["mean"] - m["lo68"], 1e-9)
                probs *= _phi((m["mean"] - r.value) / sd)
            else:
                viol += np.maximum(0, (m["mean"] - r.value) / scale)
                sd = np.maximum(m["hi68"] - m["mean"], 1e-9)
                probs *= _phi((r.value - m["mean"]) / sd)
        if pb.max_density:
            dens = ev["desc"]["density_rom"].to_numpy()
            viol += np.maximum(0, (dens - pb.max_density) / pb.max_density)
            probs *= (dens <= pb.max_density)
        return F, viol, probs

    # ------------------------------------------------------------------ NSGA-II machinery
    @staticmethod
    def _dominates(fa, fb, va, vb):
        if va == 0 and vb > 0:
            return True
        if va > 0 and vb > 0:
            return va < vb
        if va > 0 and vb == 0:
            return False
        return np.all(fa >= fb) and np.any(fa > fb)

    def _fronts(self, F, V):
        n = len(F)
        S = [[] for _ in range(n)]
        cnt = np.zeros(n, int)
        fronts = [[]]
        for p in range(n):
            for q in range(n):
                if p == q:
                    continue
                if self._dominates(F[p], F[q], V[p], V[q]):
                    S[p].append(q)
                elif self._dominates(F[q], F[p], V[q], V[p]):
                    cnt[p] += 1
            if cnt[p] == 0:
                fronts[0].append(p)
        i = 0
        while fronts[i]:
            nxt = []
            for p in fronts[i]:
                for q in S[p]:
                    cnt[q] -= 1
                    if cnt[q] == 0:
                        nxt.append(q)
            i += 1
            fronts.append(nxt)
        return fronts[:-1]

    @staticmethod
    def _crowding(F):
        n, m = F.shape
        d = np.zeros(n)
        for j in range(m):
            o = np.argsort(F[:, j])
            d[o[0]] = d[o[-1]] = np.inf
            rng = F[o[-1], j] - F[o[0], j] or 1.0
            d[o[1:-1]] += (F[o[2:], j] - F[o[:-2], j]) / rng
        return d

    def _select(self, F, V, size):
        fronts = self._fronts(F, V)
        chosen, rank = [], np.zeros(len(F), int)
        crowd = np.zeros(len(F))
        for r, fr in enumerate(fronts):
            cd = self._crowding(F[fr]) if len(fr) > 2 else np.full(len(fr), np.inf)
            for i, c in zip(fr, cd):
                rank[i], crowd[i] = r, c
            if len(chosen) + len(fr) <= size:
                chosen += fr
            else:
                order = np.argsort(-cd)
                chosen += [fr[i] for i in order[: size - len(chosen)]]
                break
        return np.array(chosen), rank, crowd

    def run(self, pb: DesignProblem, progress=None) -> dict:
        t0 = time.time()
        rng = np.random.default_rng(pb.seed)
        n = len(pb.elements)
        pop = self._repair(rng.dirichlet(np.ones(n) * 0.8, size=pb.pop_size), pb, rng)
        ev = self.evaluate(pop, pb)
        F, V, Pr = self._objectives_constraints(ev, pb)
        archive_X, archive_F, archive_V, archive_P = [pop], [F], [V], [Pr]
        for g in range(pb.generations):
            _, rank, crowd = self._select(F, V, len(F))
            kids = []
            while len(kids) < pb.pop_size:
                a, b = rng.integers(len(pop), size=2), rng.integers(len(pop), size=2)
                p1 = a[0] if (rank[a[0]], -crowd[a[0]]) < (rank[a[1]], -crowd[a[1]]) else a[1]
                p2 = b[0] if (rank[b[0]], -crowd[b[0]]) < (rank[b[1]], -crowd[b[1]]) else b[1]
                w = rng.random(n)
                child = w * pop[p1] + (1 - w) * pop[p2]              # blend crossover
                if rng.random() < 0.9:
                    child += rng.normal(0, 0.04, n) * (rng.random(n) < 0.4)   # gaussian mutation
                if rng.random() < 0.15:                                      # element swap mutation
                    i, j = rng.integers(n, size=2)
                    child[i], child[j] = child[j], child[i]
                kids.append(child)
            kids = self._repair(np.array(kids), pb, rng)
            ek = self.evaluate(kids, pb)
            Fk, Vk, Pk = self._objectives_constraints(ek, pb)
            allX = np.vstack([pop, kids])
            allF, allV, allP = np.vstack([F, Fk]), np.concatenate([V, Vk]), np.concatenate([Pr, Pk])
            keys = [tuple(np.round(x / GRID).astype(int)) for x in allX]
            _, uniq = np.unique(np.array(keys), axis=0, return_index=True)
            uniq = np.sort(uniq)
            allX, allF, allV, allP = allX[uniq], allF[uniq], allV[uniq], allP[uniq]
            sel, _, _ = self._select(allF, allV, pb.pop_size)
            pop, F, V, Pr = allX[sel], allF[sel], allV[sel], allP[sel]
            archive_X.append(kids); archive_F.append(Fk); archive_V.append(Vk); archive_P.append(Pk)
            if progress:
                progress(g + 1, pb.generations)
        AX = np.vstack(archive_X)
        keys = [tuple(np.round(x / GRID).astype(int)) for x in AX]
        _, uniq = np.unique(np.array(keys), axis=0, return_index=True)
        AX = AX[np.sort(uniq)]
        return self._report(AX, pb, time.time() - t0)

    # ------------------------------------------------------------------ results
    def _report(self, AX: np.ndarray, pb: DesignProblem, seconds: float) -> dict:
        ev = self.evaluate(AX, pb)
        F, V, Pr = self._objectives_constraints(ev, pb)
        dom = ev["domain"]
        bonus = np.zeros(len(AX))
        for j in range(F.shape[1] - 1):
            col = F[:, j]
            span = col.max() - col.min() or 1
            bonus += (col - col.min()) / span
        bonus /= max(1, F.shape[1] - 1)
        score = Pr * (0.35 + 0.65 * dom) * (1 + 0.25 * bonus)
        score = np.where(V > 0, score * 0.2, score)
        order = np.argsort(-score)
        picked: list[int] = []
        per_system: dict[tuple, int] = {}
        for i in order:
            sysk = tuple(np.where(AX[i] > 0)[0])
            if per_system.get(sysk, 0) >= 3:
                continue
            if all(np.abs(AX[i] - AX[j]).sum() / 2 >= 0.05 for j in picked):
                picked.append(i)
                per_system[sysk] = per_system.get(sysk, 0) + 1
            if len(picked) >= pb.n_results:
                break
        front = []
        if len(pb.pareto) == 2 and all(p in ev["pred"] for p in pb.pareto):
            M = np.stack([ev["pred"][p]["mean"] for p in pb.pareto], axis=1)   # frontier of the plotted (mean) values
            front = self._fronts(M, V)[0]
        cands = []
        for rank_i, i in enumerate(picked):
            comp = {e: float(AX[i, j]) for j, e in enumerate(pb.elements) if AX[i, j] > 0}
            key = comp_key(comp)
            preds = {}
            for p, r in ev["pred"].items():
                if p == "phase":
                    preds["phase"] = {"classes": r["classes"], "proba": [float(v) for v in r["proba"][i]]}
                else:
                    preds[p] = {"value": float(r["mean"][i]), "interval68": [float(r["lo68"][i]), float(r["hi68"][i])],
                                "interval90": [float(r["lo90"][i]), float(r["hi90"][i])], "unit": TARGETS[p].unit,
                                "label": TARGETS[p].label}
            measured = self.P.measured_for(key)
            reasons = self._reasons(preds, pb, float(Pr[i]), float(dom[i]))
            cands.append({
                "rank": rank_i + 1, "composition": {k: round(v * 100, 1) for k, v in comp.items()}, "formula": pretty(comp),
                "comp_key": key, "predictions": preds, "p_all_requirements": float(Pr[i]), "domain_score": float(dom[i]),
                "constraint_violation": float(V[i]), "score": float(score[i]),
                "density_rom": float(ev["desc"]["density_rom"].iloc[i]), "vec": float(ev["desc"]["vec_mean"].iloc[i]),
                "evidence": "experimental" if measured else "hypothetical", "n_measurements": len(measured),
                "nearest_known": self.P.similar(ev["C"][i], k=1)[0], "reasons": reasons,
            })
        sample = np.random.default_rng(0).choice(len(AX), size=min(600, len(AX)), replace=False)
        cloud = []
        for i in sample:
            a, b = pb.pareto
            if a in ev["pred"] and b in ev["pred"]:
                cloud.append({"x": float(ev["pred"][a]["mean"][i]), "y": float(ev["pred"][b]["mean"][i]),
                              "feasible": bool(V[i] == 0), "front": bool(i in front), "formula": pretty(
                                  {e: float(AX[i, j]) for j, e in enumerate(pb.elements) if AX[i, j] > 0})})
        front_pts = []
        a, b = pb.pareto
        if a in ev["pred"] and b in ev["pred"]:
            for i in front:
                front_pts.append({"x": float(ev["pred"][a]["mean"][i]), "y": float(ev["pred"][b]["mean"][i]),
                                  "formula": pretty({e: float(AX[i, j]) for j, e in enumerate(pb.elements) if AX[i, j] > 0}),
                                  "feasible": bool(V[i] == 0)})
            front_pts.sort(key=lambda p: p["x"])
        n_feas = int((V == 0).sum())
        return {
            "candidates": cands, "pareto": {"x": a, "y": b, "front": front_pts, "cloud": cloud},
            "n_evaluated": int(len(AX)), "n_feasible": n_feas, "seconds": round(seconds, 1),
            "limitations": [
                "All candidates are hypothetical ML suggestions until synthesised and tested.",
                "Tensile-property models have limited accuracy on unseen alloys; treat ranking as a prioritisation aid.",
                "Processing route strongly affects strength/ductility; predictions assume the selected route class only.",
                "Phase stability, castability, segregation and oxidation are not optimised.",
            ] + ([] if n_feas else ["No candidate met every threshold on the predicted mean - requirements may be unrealistic "
                                    "for the chosen elements; consider relaxing them."]),
        }

    @staticmethod
    def _reasons(preds, pb: DesignProblem, p_all: float, dom: float) -> list[str]:
        out = []
        for r in pb.requirements:
            if r.prop in preds and r.op in (">=", "<=") and r.value is not None:
                v = preds[r.prop]["value"]
                ok = v >= r.value if r.op == ">=" else v <= r.value
                out.append(f"{preds[r.prop]['label']}: predicted {v:.0f} {preds[r.prop]['unit']} "
                           f"{'meets' if ok else 'misses'} {r.op} {r.value:g}")
        out.append(f"Estimated probability of meeting all thresholds: {p_all * 100:.0f}%")
        out.append("Close to measured alloys (models reliable)" if dom >= 0.6 else
                   "Moderately far from measured alloys" if dom >= 0.35 else "Far from measured alloys - high extrapolation risk")
        return out
