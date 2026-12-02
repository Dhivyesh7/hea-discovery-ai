"""Physics-informed HEA descriptors, vectorised over many compositions.

All quantities follow the definitions commonly used in the HEA literature:
  * mixing entropy       S_mix = -R sum c_i ln c_i                         [J mol^-1 K^-1]
  * atomic size mismatch delta = 100 sqrt(sum c_i (1 - r_i / r_bar)^2)       [%]   (Miracle radii)
  * mixing enthalpy      H_mix = sum_{i<j} 4 H_ij c_i c_j                   [kJ mol^-1] (Takeuchi & Inoue 2005)
  * electronegativity difference  d_chi = sqrt(sum c_i (chi_i - chi_bar)^2) (Pauling)
  * valence electron concentration VEC = sum c_i VEC_i                       (s+p+d electrons)
  * Omega = T_m S_mix / |H_mix|   (Yang & Zhang 2012),  Lambda = S_mix / delta^2
  * rule-of-mixtures melting point, density and supply-risk (HHI) indicators.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable, Mapping

import numpy as np
import pandas as pd

from .elements import element_table, pair_enthalpy, supported_elements

R_GAS = 8.314462618

DESCRIPTOR_NAMES = [
    "n_elements", "s_mix", "delta", "h_mix", "omega", "lambda_param",
    "chi_mean", "d_chi", "vec_mean", "vec_std", "tm_mean", "tm_std",
    "r_mean", "mass_mean", "density_rom", "min_pair_h", "max_frac", "min_frac",
    "hhi_p", "h_pair_coverage",
]

DESCRIPTOR_INFO = {
    "n_elements": ("Number of elements", "", "Count of elements above 0.1 at.%"),
    "s_mix": ("Mixing entropy", "J/mol·K", "Ideal configurational entropy −RΣc·ln c"),
    "delta": ("Atomic size difference δ", "%", "Size mismatch with Miracle metallic radii"),
    "h_mix": ("Mixing enthalpy ΔH_mix", "kJ/mol", "Miedema/Takeuchi–Inoue regular-solution estimate"),
    "omega": ("Ω parameter", "", "T_m·ΔS_mix/|ΔH_mix| (Yang & Zhang 2012), capped at 50"),
    "lambda_param": ("Λ parameter", "", "ΔS_mix/δ² (Singh et al. 2014), capped at 10"),
    "chi_mean": ("Mean electronegativity", "", "Pauling scale"),
    "d_chi": ("Electronegativity difference Δχ", "", "Concentration-weighted std of Pauling χ"),
    "vec_mean": ("Valence electron concentration", "", "Mean s+p+d electrons"),
    "vec_std": ("VEC spread", "", "Concentration-weighted std of VEC"),
    "tm_mean": ("Mean melting point", "K", "Rule of mixtures"),
    "tm_std": ("Melting point spread", "K", "Concentration-weighted std"),
    "r_mean": ("Mean metallic radius", "pm", "Miracle radii"),
    "mass_mean": ("Mean atomic mass", "g/mol", ""),
    "density_rom": ("Estimated density", "g/cm³", "Rule of mixtures on molar volume (not measured)"),
    "min_pair_h": ("Most negative pair enthalpy", "kJ/mol", "Strongest binary attraction; intermetallic tendency"),
    "max_frac": ("Largest fraction", "", ""),
    "min_frac": ("Smallest fraction", "", ""),
    "hhi_p": ("Supply concentration (HHI-production)", "", "Gaultois et al. 2013, mole-fraction weighted"),
    "h_pair_coverage": ("Pair-enthalpy coverage", "", "Fraction of element pairs with tabulated ΔH (data quality flag)"),
}


@lru_cache(maxsize=1)
def _tables():
    els = supported_elements()
    t = element_table().loc[els]
    n = len(els)
    H = np.zeros((n, n))
    known = np.zeros((n, n))
    for i, a in enumerate(els):
        for j, b in enumerate(els):
            if i < j:
                h = pair_enthalpy(a, b)
                if h is not None:
                    H[i, j] = H[j, i] = h
                    known[i, j] = known[j, i] = 1.0
    hhi = t["hhi_production"].astype(float)
    hhi = hhi.fillna(hhi.median())
    return {
        "els": els,
        "index": {e: i for i, e in enumerate(els)},
        "r": t["miracle_radius_pm"].to_numpy(float),
        "chi": t["electronegativity"].to_numpy(float),
        "vec": t["vec"].to_numpy(float),
        "tm": t["melting_K"].to_numpy(float),
        "m": t["atomic_weight"].to_numpy(float),
        "rho": t["density_g_cm3"].to_numpy(float),
        "hhi": hhi.to_numpy(float),
        "H": H,
        "known": known,
    }


def element_space() -> list[str]:
    return _tables()["els"]


def to_matrix(comps: Iterable[Mapping[str, float]]) -> np.ndarray:
    tb = _tables()
    idx = tb["index"]
    comps = list(comps)
    X = np.zeros((len(comps), len(idx)))
    for k, c in enumerate(comps):
        for el, f in c.items():
            if el not in idx:
                raise KeyError(f"Element {el} has incomplete property data and cannot be featurised")
            X[k, idx[el]] = f
    s = X.sum(axis=1, keepdims=True)
    s[s == 0] = 1
    return X / s


def _wstd(C: np.ndarray, v: np.ndarray, mean: np.ndarray) -> np.ndarray:
    return np.sqrt(np.clip((C * (v[None, :] - mean[:, None]) ** 2).sum(axis=1), 0, None))


def compute_matrix(C: np.ndarray) -> pd.DataFrame:
    """Descriptors for a (n_samples, n_elements_space) matrix of atomic fractions."""
    tb = _tables()
    C = np.asarray(C, float)
    present = C > 1e-3
    with np.errstate(divide="ignore", invalid="ignore"):
        logc = np.where(C > 0, np.log(np.where(C > 0, C, 1)), 0.0)
    s_mix = -R_GAS * (C * logc).sum(axis=1)
    r_mean = C @ tb["r"]
    delta = 100 * np.sqrt((C * (1 - tb["r"][None, :] / r_mean[:, None]) ** 2).sum(axis=1))
    # H_mix = sum_{i<j} 4 H_ij c_i c_j = 2 * c^T H c
    h_mix = 2.0 * np.einsum("ni,ij,nj->n", C, tb["H"], C)
    pair_w = np.einsum("ni,nj->nij", C, C)
    off = 1 - np.eye(C.shape[1])
    tot_w = (pair_w * off).sum(axis=(1, 2))
    cov_w = (pair_w * off * tb["known"]).sum(axis=(1, 2))
    coverage = np.where(tot_w > 0, cov_w / np.where(tot_w > 0, tot_w, 1), 1.0)
    pres_pair = np.einsum("ni,nj->nij", present.astype(float), present.astype(float)) * off
    hp = np.where(pres_pair > 0, tb["H"][None, :, :], np.inf)
    min_pair = hp.reshape(len(C), -1).min(axis=1)
    min_pair = np.where(np.isfinite(min_pair), min_pair, 0.0)
    chi_mean = C @ tb["chi"]
    vec_mean = C @ tb["vec"]
    tm_mean = C @ tb["tm"]
    mass_mean = C @ tb["m"]
    vol = C @ (tb["m"] / tb["rho"])
    density = mass_mean / vol
    with np.errstate(divide="ignore", invalid="ignore"):
        omega = np.where(np.abs(h_mix) > 1e-6, tm_mean * s_mix / (np.abs(h_mix) * 1000.0), 50.0)
        lam = np.where(delta > 1e-6, s_mix / delta ** 2, 10.0)
    masked = np.where(present, C, np.nan)
    df = pd.DataFrame({
        "n_elements": present.sum(axis=1).astype(float),
        "s_mix": s_mix,
        "delta": delta,
        "h_mix": h_mix,
        "omega": np.clip(omega, 0, 50),
        "lambda_param": np.clip(lam, 0, 10),
        "chi_mean": chi_mean,
        "d_chi": _wstd(C, tb["chi"], chi_mean),
        "vec_mean": vec_mean,
        "vec_std": _wstd(C, tb["vec"], vec_mean),
        "tm_mean": tm_mean,
        "tm_std": _wstd(C, tb["tm"], tm_mean),
        "r_mean": r_mean,
        "mass_mean": mass_mean,
        "density_rom": density,
        "min_pair_h": min_pair,
        "max_frac": np.nanmax(masked, axis=1),
        "min_frac": np.nanmin(masked, axis=1),
        "hhi_p": C @ tb["hhi"],
        "h_pair_coverage": coverage,
    })
    return df[DESCRIPTOR_NAMES]


def compute(comps: Iterable[Mapping[str, float]]) -> pd.DataFrame:
    return compute_matrix(to_matrix(comps))


def thermo_rules(d: Mapping[str, float]) -> dict:
    """Classic empirical phase-formation rules, reported for interpretation only (not used as ground truth)."""
    vec = d["vec_mean"]
    return {
        "solid_solution_criteria": {
            "delta_le_6.6": d["delta"] <= 6.6,
            "omega_ge_1.1": d["omega"] >= 1.1,
            "hmix_between_-22_and_7": -22 <= d["h_mix"] <= 7,
        },
        "vec_rule": "FCC favoured (VEC ≥ 8.0)" if vec >= 8.0 else ("BCC favoured (VEC < 6.87)" if vec < 6.87 else "FCC+BCC mixture region (6.87 ≤ VEC < 8.0)"),
        "reference": "Guo et al., J. Appl. Phys. 109, 103505 (2011); Yang & Zhang, Mater. Chem. Phys. 132, 233 (2012)",
    }
