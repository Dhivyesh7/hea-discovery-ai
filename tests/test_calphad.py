"""CALPHAD feature table, lookup rules and the fallback path (no pycalphad needed)."""
import numpy as np
import pytest

from hea import calphad as CAL
from hea.descriptors import to_matrix
from hea.ml import dataset as DS
from hea.ml.features import build_from_matrix
from hea.ml.targets import TARGETS


def test_database_and_table_present():
    assert CAL.TDB_PATH.exists()
    T = CAL.table()
    assert len(T) > 1500
    for t in CAL.TEMPS_C:      # phase fractions of each alloy sum to 1
        s = T[[f"cal_{g}_{t}" for g in CAL.PHASE_GROUPS]].sum(axis=1)
        assert (abs(s - 1) < 0.02).mean() > 0.99


def test_lookup_known_alloy_and_uncovered_element():
    row, src = CAL.lookup({"Co": 0.25, "Cr": 0.25, "Fe": 0.25, "Ni": 0.25})
    assert src == "precomputed" and row["cal_FCC_1000"] > 0.95       # CoCrFeNi: single FCC
    row, src = CAL.lookup({"Mo": 0.25, "Nb": 0.25, "Ta": 0.25, "W": 0.25})
    assert src == "precomputed" and row["cal_BCCB2_1000"] > 0.95     # NbMoTaW: single BCC
    assert CAL.lookup({"Fe": 0.5, "Ni": 0.3, "Si": 0.2})[1] == "not_covered"


def test_unknown_alloy_marked_missing_without_live():
    comps = [{"Co": 0.25, "Cr": 0.25, "Fe": 0.25, "Ni": 0.25}, {"Co": 0.31, "Cr": 0.17, "Fe": 0.29, "Ni": 0.23}, {"Fe": 0.5, "Si": 0.5}]
    X = build_from_matrix(to_matrix(comps), DS.element_vocab(), "as_cast", 25.0, False, calphad=True, calphad_live=False)
    assert list(X.attrs["calphad_missing"]) == [False, True, False]
    assert X.cal_covered.tolist() == [1.0, 0.0, 0.0]
    assert set(CAL.FEATURES) <= set(X.columns)


def test_only_adopted_targets_use_calphad():
    assert {k for k, s in TARGETS.items() if DS.uses_calphad(s)} == set(CAL.CALPHAD_TARGETS)


def test_fallback_used_when_calphad_missing():
    from hea.services.predictor import get_predictor
    P = get_predictor()
    b = P.bundles.get("ys_T")
    if b is None or "fallback" not in b:
        pytest.skip("models trained without CALPHAD")
    C = to_matrix([{"Co": 0.25, "Cr": 0.25, "Fe": 0.25, "Ni": 0.25}, {"Co": 0.31, "Cr": 0.17, "Fe": 0.29, "Ni": 0.23}])
    r = P.predict_matrix(C, "as_cast", 25.0, targets=["ys_T"], calphad_live=False)["ys_T"]
    assert r["calphad_used"].tolist() == [True, False]
    assert np.all(np.isfinite(r["mean"])) and np.all(r["lo90"] <= r["mean"]) and np.all(r["mean"] <= r["hi90"])
