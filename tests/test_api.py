"""Integration tests for the HTTP API. Require trained models (skipped otherwise)."""
import pytest

from hea.paths import MODELS

pytestmark = pytest.mark.skipif(not (MODELS / "hardness.joblib").exists(), reason="models not trained")


@pytest.fixture(scope="module")
def client():
    from api.app import app
    try:
        from starlette.testclient import TestClient
        return TestClient(app)
    except Exception:  # httpx not installed
        from tests.asgi_client import ASGIClient
        return ASGIClient(app)


def test_health_and_meta(client):
    assert client.get("/api/health").json()["status"] == "ok"
    m = client.get("/api/meta").json()
    assert any(e["symbol"] == "Fe" and e["supported"] for e in m["elements"])
    assert {t["key"] for t in m["targets"]} >= {"hardness", "ys_T", "uts_T", "elongation_T", "ys_C", "phase"}


def test_predict_known_alloy(client):
    r = client.post("/api/predict", json={"composition": {"Co": 20, "Cr": 20, "Fe": 20, "Mn": 20, "Ni": 20}, "processing": "CAST", "explain": True})
    assert r.status_code == 200, r.text
    res = r.json()["results"][0]
    p = res["properties"]["hardness"]
    assert p["interval95"][0] <= p["interval90"][0] <= p["value"] <= p["interval90"][1] <= p["interval95"][1]
    assert 80 < p["value"] < 400                       # Cantor alloy is soft (published ~120-200 HV as cast)
    assert res["measured"], "Cantor alloy must have literature records"
    assert all(m["doi"] for m in res["measured"])
    assert res["phase"]["predicted"] == "FCC"
    ex = res["explanations"]["hardness"]
    assert ex["check_sum"] == pytest.approx(ex["prediction"], rel=1e-6)
    assert res["suitability"]["applications"]
    assert res["evidence_type"] == "experimental"


def test_out_of_domain_flag(client):
    r = client.post("/api/predict", json={"composition": {"Li": 30, "Mg": 30, "Sc": 20, "Ga": 20}, "suitability": False})
    assert r.status_code == 200
    assert r.json()["results"][0]["overall_domain"] in ("out-of-domain", "partly out-of-domain")


def test_bad_input(client):
    assert client.post("/api/predict", json={"composition": {"Fe": 100}}).status_code == 422
    assert client.post("/api/predict", json={"composition": "Xx2Fe"}).status_code == 422
    assert client.post("/api/predict", json={}).status_code == 422


def test_hardness_increases_with_al_in_alcocrfeni(client):
    """Well-known trend: Al additions to CoCrFeNi raise hardness (FCC -> BCC/B2)."""
    comps = [f"Al{x}CoCrFeNi" for x in (0.0, 0.5, 1.0, 1.5)]
    comps[0] = "CoCrFeNi"
    r = client.post("/api/predict", json={"compositions": comps, "suitability": False}).json()["results"]
    hv = [x["properties"]["hardness"]["value"] for x in r]
    assert hv[-1] > hv[0] + 150


def test_inverse_design(client):
    body = {"elements": ["Al", "Co", "Cr", "Fe", "Ni", "Ti"], "requirements": [{"prop": "hardness", "op": ">=", "value": 500}],
            "pareto": ["hardness", "elongation_T"], "generations": 4, "pop_size": 24, "n_min": 4, "n_max": 6, "n_results": 5}
    r = client.post("/api/inverse", json=body)
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["candidates"]
    for c in res["candidates"]:
        assert sum(c["composition"].values()) == pytest.approx(100, abs=0.6)
        assert 4 <= len(c["composition"]) <= 6
        assert set(c["composition"]) <= set(body["elements"])
        assert c["evidence"] in ("hypothetical", "experimental")
    assert res["pareto"]["front"]


def test_recommend(client):
    r = client.post("/api/recommend", json={"elements": ["Hf", "Nb", "Ta", "Ti", "Zr", "Mo"], "objective": "ys_C", "n": 3, "n_random": 300})
    assert r.status_code == 200, r.text
    recs = r.json()["recommendations"]
    assert len(recs) == 3 and all(x["why"] and x["verify"] for x in recs)


def test_literature_and_stats(client):
    r = client.get("/api/literature", params={"elements": "Co,Cr,Fe,Mn,Ni", "mode": "exact"}).json()
    assert r["n_papers"] > 5
    assert all(p["url"] is None or p["url"].startswith("https://doi.org/") for p in r["papers"])
    s = client.get("/api/dataset/stats").json()
    assert s["n_records"] > 5000
    r = client.get("/api/literature", params={"prop": "max_strength_C", "limit": 3}).json()
    assert r["n_records"] > 0


def test_report_pdf(client):
    r = client.post("/api/report", json={"composition": "AlCoCrFeNi"})
    assert r.status_code == 200
    assert r.content[:4] == b"%PDF"


def test_frontend_served(client):
    assert "HEA Discovery AI" in client.get("/").text
    assert client.get("/assets/js/app.js").status_code == 200
