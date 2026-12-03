"""Physics-based strengthening descriptors (hybrid ML inputs).

1. Solid-solution strengthening, reduced-form elasticity theories of random alloys
   FCC: Varvenne, Luque & Curtin, Acta Mater. 118, 164 (2016)            (alpha = 0.123, b = a/sqrt2,  a^3 = 4 V)
   BCC: Maresca & Curtin, Acta Mater. 182, 235 (2020) (edge dislocations) (alpha = 1/12,  b = a*sqrt3/2, a^3 = 2 V)
       tau_y0 = A * alpha^(-1/3) * mu * ((1+nu)/(1-nu))^(4/3) * (sum_n c_n dV_n^2 / b^6)^(2/3)
       dE_b   = Bc * alpha^(1/3) * mu * b^3 * ((1+nu)/(1-nu))^(2/3) * (sum_n c_n dV_n^2 / b^6)^(1/3)
       sigma_y(T) = M * tau_y0 * [1 - (kT/dE_b * ln(eps0/eps))^(2/3)],  M = 3.06, ln(eps0/eps) = ln(1e4/1e-3)
       (A, Bc) = (0.01785, 1.5618) for FCC and (0.040, 2.00) for BCC.
   Inputs are rule-of-mixtures shear modulus and Poisson ratio and Vegard's-law misfit volumes from elemental atomic
   volumes. The published models use alloy-specific apparent volumes and elastic constants, so these are
   *physics-informed estimates* used as model inputs - not a reproduction of the published predictions.
2. Modulus mismatch  dG = sqrt(sum c (1 - G_i/G_mean)^2).
3. Hall-Petch term   d^(-1/2) [um^-1/2] when the grain size is known (0 otherwise; see p_grain_known).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .descriptors import element_space
from .paths import RESOURCES

PHYS_NAMES = ["phys_G_mean", "phys_nu_mean", "phys_dG", "phys_misfit", "phys_ss_fcc_0K", "phys_ss_bcc_0K",
              "phys_ss_fcc_T", "phys_ss_bcc_T", "phys_ss_vec", "phys_hp", "phys_elastic_coverage"]

PHYS_INFO = {
    "phys_G_mean": ("Mean shear modulus", "GPa", "Rule of mixtures (cross-checked elemental data)"),
    "phys_nu_mean": ("Mean Poisson ratio", "", "Rule of mixtures"),
    "phys_dG": ("Shear-modulus mismatch", "", "sqrt(sum c (1 - G_i/G)^2)"),
    "phys_misfit": ("Misfit-volume parameter", "", "sum c dV^2 / b^6 (Vegard volumes)"),
    "phys_ss_fcc_0K": ("Solid-solution strength, FCC model, 0 K", "MPa", "Varvenne-Curtin reduced form"),
    "phys_ss_bcc_0K": ("Solid-solution strength, BCC model, 0 K", "MPa", "Maresca-Curtin edge model, reduced form"),
    "phys_ss_fcc_T": ("Solid-solution strength, FCC model, test T", "MPa", "with thermal activation"),
    "phys_ss_bcc_T": ("Solid-solution strength, BCC model, test T", "MPa", "with thermal activation"),
    "phys_ss_vec": ("Solid-solution strength (VEC-selected lattice)", "MPa", "FCC model if VEC >= 8, BCC if < 6.87, mean otherwise"),
    "phys_hp": ("Hall-Petch term d^-1/2", "µm^-1/2", "0 when grain size unknown"),
    "phys_elastic_coverage": ("Elastic-data coverage", "", "atomic fraction with shear modulus data"),
}

K_B = 8.617333262e-5          # eV/K
GPA_A3_TO_EV = 1e9 * 1e-30 / 1.602176634e-19
LN_RATE = np.log(1e4 / 1e-3)


@lru_cache(maxsize=1)
def _elastic():
    els = element_space()
    e = pd.read_csv(RESOURCES / "elastic.csv").set_index("symbol").reindex(els)
    vec = pd.read_csv(RESOURCES / "elements.csv").set_index("symbol").reindex(els)["vec"]
    return (e["shear_modulus_GPa"].to_numpy(float), e["poisson"].to_numpy(float),
            e["atomic_volume_A3"].to_numpy(float), vec.to_numpy(float))


def _ss(mu, nu, V, misfit_sum, T, lattice):
    if lattice == "fcc":
        A, Bc, alpha, M = 0.01785, 1.5618, 0.123, 3.06
        a = (4 * V) ** (1 / 3)
        b = a / np.sqrt(2)
    else:
        A, Bc, alpha, M = 0.040, 2.00, 1 / 12, 3.067
        a = (2 * V) ** (1 / 3)
        b = a * np.sqrt(3) / 2
    x = misfit_sum / b ** 6
    f = (1 + nu) / (1 - nu)
    tau0 = A * alpha ** (-1 / 3) * mu * f ** (4 / 3) * x ** (2 / 3) * 1000.0            # MPa (mu in GPa)
    dEb = Bc * alpha ** (1 / 3) * mu * b ** 3 * f ** (2 / 3) * x ** (1 / 3) * GPA_A3_TO_EV  # eV
    with np.errstate(divide="ignore", invalid="ignore"):
        thermal = 1 - np.clip(K_B * np.asarray(T) / np.where(dEb > 0, dEb, np.nan) * LN_RATE, 0, 1) ** (2 / 3)
    thermal = np.nan_to_num(thermal, nan=0.0)
    return M * tau0, M * tau0 * np.clip(thermal, 0, 1)


def compute(C: np.ndarray, temps_C=None, grain_um=None) -> pd.DataFrame:
    G, NU, VOL, VEC = _elastic()
    C = np.asarray(C, float)
    n = len(C)
    has = ~np.isnan(G) & ~np.isnan(NU)
    Ce = np.where(has[None, :], C, 0.0)
    cov = Ce.sum(axis=1)
    w = Ce / np.where(cov[:, None] > 0, cov[:, None], 1)
    Gm = w @ np.nan_to_num(G)
    num = w @ np.nan_to_num(NU)
    dG = np.sqrt(np.clip((w * (1 - np.nan_to_num(G)[None, :] / np.where(Gm[:, None] > 0, Gm[:, None], 1)) ** 2).sum(axis=1), 0, None))
    hv = ~np.isnan(VOL)
    Cv = np.where(hv[None, :], C, 0.0)
    Cv = Cv / np.where(Cv.sum(axis=1, keepdims=True) > 0, Cv.sum(axis=1, keepdims=True), 1)
    Vm = Cv @ np.nan_to_num(VOL)
    misfit_sum = (Cv * (np.nan_to_num(VOL)[None, :] - Vm[:, None]) ** 2).sum(axis=1)
    T = np.full(n, 298.15) if temps_C is None else np.broadcast_to(np.asarray(temps_C, float) + 273.15, (n,))
    fcc0, fccT = _ss(Gm, num, Vm, misfit_sum, T, "fcc")
    bcc0, bccT = _ss(Gm, num, Vm, misfit_sum, T, "bcc")
    vec = C @ np.nan_to_num(VEC)
    ss_vec = np.where(vec >= 8.0, fccT, np.where(vec < 6.87, bccT, 0.5 * (fccT + bccT)))
    if grain_um is None:
        hp = np.zeros(n)
    else:
        g = np.broadcast_to(np.asarray(grain_um, float), (n,))
        hp = np.where(g > 0, 1.0 / np.sqrt(np.where(g > 0, g, 1)), 0.0)
    b = (4 * Vm) ** (1 / 3) / np.sqrt(2)
    out = pd.DataFrame({
        "phys_G_mean": Gm, "phys_nu_mean": num, "phys_dG": dG, "phys_misfit": misfit_sum / b ** 6 * 1e3,
        "phys_ss_fcc_0K": fcc0, "phys_ss_bcc_0K": bcc0, "phys_ss_fcc_T": fccT, "phys_ss_bcc_T": bccT,
        "phys_ss_vec": ss_vec, "phys_hp": hp, "phys_elastic_coverage": cov,
    })
    return out[PHYS_NAMES]
