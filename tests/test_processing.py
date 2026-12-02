"""Tests for the detailed processing-history representation and the Zenodo importer."""
import pandas as pd
import pytest

from hea.data.build import load_debnath2026
from hea.data.processing import PROC_FEATURES, coarse_from_features, route_features, user_processing


def test_route_code_parsing():
    d = route_features("AAM+H+WQ+CR+A+WQ")
    assert d["p_melt"] == d["p_homogenized"] == d["p_cold_worked"] == d["p_annealed"] == d["p_quenched"] == 1
    assert d["p_powder"] == d["p_am"] == d["p_aged"] == 0
    assert coarse_from_features(d) == "WROUGHT"
    assert route_features("MA+HTHIPMSA(HIP)")["p_powder"] == 1 and route_features("MA+HTHIPMSA(HIP)")["p_hip"] == 1
    assert route_features("LDED(DED)+A")["p_am"] == 1
    assert route_features("VAM+H+WQ+AT")["p_aged"] == 1


def test_coarse_only_and_parameters():
    d = route_features(None, "WROUGHT", grain_size_um=10)
    assert d["p_detail_known"] == 0 and d["p_deformed"] == 1 and d["p_grain_known"] == 1
    assert d["p_grain_log10_um"] == pytest.approx(1.0)
    d = route_features(float("nan"), float("nan"))
    assert d["p_other"] == 1
    d = route_features("AAM", None, cold_reduction_pct=60, anneal_T_C=900, anneal_t_h=10)
    assert d["p_cold_worked"] == 1 and d["p_anneal_known"] == 1 and d["p_anneal_t_log10_h"] == pytest.approx(1.0)
    assert set(PROC_FEATURES) <= set(d)


def test_user_processing_specs():
    d, cls, label = user_processing({"route": "melt", "homogenized": True, "hom_T_C": 1200, "cold_reduction_pct": 70,
                                     "annealed": True, "anneal_T_C": 800, "anneal_t_h": 1, "cooling": "water"})
    assert cls == "WROUGHT" and "cold rolled 70%" in label and d["p_anneal_T_C"] == 800
    assert user_processing("CAST")[1] == "CAST"
    assert user_processing("powder")[1] == "POWDER"
    assert user_processing({"route": "am", "aged": True})[1] == "OTHER"
    with pytest.raises(ValueError):
        user_processing("not-a-route")


def test_debnath_importer(tmp_path):
    cols = ["Al", "Co", "Cr", "Cu", "Fe", "Hf", "Mn", "Mo", "Nb", "Ni", "Ta", "Ti", "V", "W", "Zr", "Hom_Temp(K)", "Hom_Time(h)",
            "CR(%)", "Anneal_Temp(K)", "Anneal_Time(h)", "YS(Mpa)", "El(%)", "composition", "doi", "url"]
    row = {c: 0 for c in cols}
    row.update({"Co": 0.2, "Cr": 0.2, "Fe": 0.2, "Mn": 0.2, "Ni": 0.2, "Hom_Temp(K)": 1473.15, "Hom_Time(h)": 24, "CR(%)": 70,
                "Anneal_Temp(K)": 1073.15, "Anneal_Time(h)": 1, "YS(Mpa)": 410, "El(%)": 45, "composition": "CoCrFeMnNi",
                "doi": "https://doi.org/10.1016/j.actamat.2013.06.018", "url": "x"})
    pd.DataFrame([row]).to_csv(tmp_path / "training_dataset_aggregated.csv", index=False)
    log = {}
    recs = load_debnath2026(tmp_path, log)
    assert {r["property"] for r in recs} == {"ys", "elongation"}
    r = recs[0]
    assert r["test_mode"] == "T" and r["doi"] == "10.1016/j.actamat.2013.06.018"
    assert r["anneal_T_C"] == pytest.approx(800) and r["hom_T_C"] == pytest.approx(1200) and r["cold_reduction_pct"] == 70
    assert r["coarse_hint"] == "WROUGHT"
