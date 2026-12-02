"""Unit tests that do not need trained models."""
import itertools
import math

import numpy as np
import pytest

from hea.composition import CompositionError, comp_key, normalize, parse_formula, validate_user_composition
from hea.data.build import HV_PER_PA, norm_doi
from hea.data.processing import classify_phase, classify_processing
from hea.descriptors import compute, thermo_rules
from hea.ml import uncertainty as U
from hea.ml.evaluate import regression_metrics
from hea.ml.explain import permutation_shap


# ---------------------------------------------------------------- composition parsing
@pytest.mark.parametrize("formula,expected", [
    ("AlCoCrFeNi", {"Al": 0.2, "Co": 0.2, "Cr": 0.2, "Fe": 0.2, "Ni": 0.2}),
    ("Al0.5CoCrFeNi", {"Al": 0.5 / 4.5, "Co": 1 / 4.5, "Cr": 1 / 4.5, "Fe": 1 / 4.5, "Ni": 1 / 4.5}),
    ("Ti30 Zr30 Hf16 Nb24", {"Ti": 0.30, "Zr": 0.30, "Hf": 0.16, "Nb": 0.24}),
    ("Zr Nb Ta Hf0.2", {"Zr": 1 / 3.2, "Nb": 1 / 3.2, "Ta": 1 / 3.2, "Hf": 0.2 / 3.2}),
    ("(FeCoNi)86Al7Ti7", {"Fe": 86 / 300, "Co": 86 / 300, "Ni": 86 / 300, "Al": 0.07, "Ti": 0.07}),
    ("Al_{0.3}CoCrFeNi", {"Al": 0.3 / 4.3, "Co": 1 / 4.3, "Cr": 1 / 4.3, "Fe": 1 / 4.3, "Ni": 1 / 4.3}),
])
def test_parse_and_normalise(formula, expected):
    got = normalize(formula)
    assert set(got) == set(expected)
    for k, v in expected.items():
        assert got[k] == pytest.approx(v, abs=1e-9)
    assert sum(got.values()) == pytest.approx(1.0)


def test_bad_formulas():
    for bad in ["", "Xx2Fe", "Fe-Ni", "12Fe"]:
        with pytest.raises(CompositionError):
            normalize(bad)


def test_comp_key_is_order_invariant():
    assert comp_key(normalize("NiFeCoCrAl")) == comp_key(normalize("AlCoCrFeNi"))


def test_user_validation_warnings():
    fr, w = validate_user_composition({"Fe": 60, "Ni": 30, "Cr": 20})
    assert sum(fr.values()) == pytest.approx(1)
    assert any("normalised" in x for x in w) and any("50 at.%" in x for x in w)
    with pytest.raises(CompositionError):
        validate_user_composition({"Fe": 100})


def test_parse_formula_raw_amounts():
    assert parse_formula("Al0.25CoFeNi") == {"Al": 0.25, "Co": 1.0, "Fe": 1.0, "Ni": 1.0}


# ---------------------------------------------------------------- descriptors (literature values)
def test_descriptors_reference_alloys():
    d = compute([normalize("AlCoCrFeNi"), normalize("CoCrFeMnNi"), normalize("HfNbTaTiZr")])
    # ideal 5-component mixing entropy = R ln 5
    assert d.s_mix.iloc[0] == pytest.approx(8.314462618 * math.log(5), rel=1e-6)
    # Takeuchi-Inoue based mixing enthalpies reported in the literature
    assert d.h_mix.iloc[0] == pytest.approx(-12.32, abs=0.01)
    assert d.h_mix.iloc[1] == pytest.approx(-4.16, abs=0.01)
    assert d.h_mix.iloc[2] == pytest.approx(2.72, abs=0.01)
    assert d.vec_mean.iloc[0] == pytest.approx(7.2)
    assert d.vec_mean.iloc[1] == pytest.approx(8.0)
    assert d.n_elements.tolist() == [5, 5, 5]
    assert (d.h_pair_coverage == 1).all()


def test_vec_rule_text():
    d = compute([normalize("CoCrFeMnNi")]).iloc[0].to_dict()
    assert "FCC" in thermo_rules(d)["vec_rule"]


# ---------------------------------------------------------------- harmonisation
@pytest.mark.parametrize("raw,cls", [("AC", "CAST"), ("AAM+H+WQ", "ANNEAL"), ("AAM+CR+A+WQ", "WROUGHT"), ("BM+CIP+AAM", "POWDER"),
                                     ("LAAM(DED)", "OTHER"), ("MA+HTHIPMSA(HIP)", "POWDER"), ("WROUGHT", "WROUGHT"), (None, None)])
def test_processing(raw, cls):
    assert classify_processing(raw) == cls


@pytest.mark.parametrize("raw,cls", [("FCC", "FCC"), ("BCC+BCC", "BCC"), ("FCC+BCC", "FCC+BCC"), ("BCC+B2", "IM-containing"),
                                     ("FCC+Sec.", "IM-containing"), ("BCC+Laves", "IM-containing"), ("BCC+?", None), ("amorphous", None), ("Other", None)])
def test_phase(raw, cls):
    assert classify_phase(raw) == cls


def test_units_and_doi():
    assert 2157540000.0 * HV_PER_PA == pytest.approx(220.0, abs=0.01)
    assert norm_doi("https://doi.org/10.1016/J.ACTAMAT.2011.06.041 ") == "10.1016/j.actamat.2011.06.041"


# ---------------------------------------------------------------- uncertainty
def test_conformal_coverage_on_synthetic_data():
    rng = np.random.default_rng(0)
    n = 4000
    sigma = rng.uniform(0.5, 2.0, n)
    resid = rng.normal(0, sigma)
    groups = np.arange(n) // 4
    cov = U.coverage_check(resid, sigma, groups, n_rep=10)
    for lvl in ("0.68", "0.9", "0.95"):
        assert abs(cov[lvl]["mean"] - float(lvl)) < 0.03


def test_conformal_quantile_finite_sample():
    s = np.arange(1, 101, dtype=float)
    assert U.conformal_quantile(s, 0.9) == 91.0


# ---------------------------------------------------------------- SHAP estimator
def test_permutation_shap_matches_exact_shapley():
    rng = np.random.default_rng(1)
    w = np.array([3.0, -2.0, 0.5, 1.0])

    def f(Z):  # non-additive test function with an interaction
        return Z @ w + 2.0 * Z[:, 0] * Z[:, 1]
    x = np.array([1.0, 2.0, -1.0, 0.5])
    bg = rng.normal(size=(30, 4))
    groups = [[0], [1], [2], [3]]
    phi, base = permutation_shap(f, x, bg, groups, n_perm=400, seed=0)
    # exact interventional Shapley by subset enumeration
    P = 4
    exact = np.zeros(P)

    def v(S):
        Z = bg.copy()
        Z[:, list(S)] = x[list(S)]
        return f(Z).mean()
    for i in range(P):
        others = [j for j in range(P) if j != i]
        for k in range(P):
            for S in itertools.combinations(others, k):
                wgt = math.factorial(k) * math.factorial(P - k - 1) / math.factorial(P)
                exact[i] += wgt * (v(S + (i,)) - v(S))
    assert np.allclose(phi, exact, atol=0.15)
    assert base + phi.sum() == pytest.approx(f(x[None, :])[0], abs=1e-9)  # local accuracy is exact


def test_regression_metrics():
    m = regression_metrics([100, 200, 300], [110, 190, 330], abs_tol=15)
    assert m["mae"] == pytest.approx(50 / 3)
    assert m["within_10pct"] == pytest.approx(1.0)
    assert m["within_abs_tol"] == pytest.approx(2 / 3)
