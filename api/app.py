"""HEA Discovery AI - HTTP API and static frontend server (Starlette / ASGI).

Run:  uvicorn api.app:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from hea import calphad as CAL
from hea import __version__
from hea.composition import CompositionError
from hea.data.processing import PHASE_CLASSES, PROCESS_CLASSES, PROCESS_PRESETS, user_processing
from hea.data.sources import ELEMENT_DATA_CITATIONS, SOURCES
from hea.descriptors import DESCRIPTOR_INFO, element_space
from hea.elements import periodic_layout
from hea.ml.targets import TARGETS
from hea.paths import FRONTEND, MODELS, PROCESSED
from hea.services import literature as LIT
from hea.services import suitability as SU
from hea.services.inverse import DesignProblem, Designer, Requirement
from hea.services.predictor import get_predictor
from hea.services.recommend import recommend
from hea.services.report import build_pdf


def _sanitize(o):
    if isinstance(o, dict):
        return {str(k): _sanitize(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_sanitize(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return _sanitize(o.tolist())
    return o


def ok(data, status=200):
    return JSONResponse(_sanitize(data), status_code=status)


async def body(request: Request) -> dict:
    try:
        return await request.json()
    except Exception:
        raise HTTPException(400, "Request body must be JSON")


def _proc(v):
    """Processing: a coarse class ('CAST'), a preset key ('cr_annealed') or a detailed dict (see hea/data/processing.py)."""
    if v in (None, "", "unspecified"):
        return "as_cast"
    try:
        user_processing(v)
    except (ValueError, TypeError) as e:
        raise HTTPException(422, f"Invalid processing: {e}")
    return v


def _hot_strength(P, comp, processing):
    out = {}
    if "ys_C" not in P.bundles:
        return out
    for t in (800, 1000):
        r = P.predict([comp], processing=processing, temperature_C=t, neighbours=1)[0]["properties"]["ys_C"]
        out[t] = r
    return out


# ---------------------------------------------------------------------------- endpoints
async def health(request):
    P = get_predictor()
    return ok({"status": "ok", "version": __version__, "models": list(P.bundles)})


def _coverage(meas):
    m = meas[meas.property != "phase"]
    return {"detail": float(m.p_detail_known.mean()), "grain": float(m.p_grain_known.mean()),
            "anneal": float(m.p_anneal_known.mean()), "cold_reduction": float(m.p_cr_known.mean())}


async def meta(request):
    P = get_predictor()
    m = P.metrics.get("targets", {})
    targets = []
    for k, t in TARGETS.items():
        mm = m.get(k, {})
        v = mm.get("validation", {}).get("composition_grouped_nested", {})
        targets.append({"key": k, "label": t.label, "unit": t.unit, "kind": t.kind, "description": t.description,
                        "available": k in P.bundles, "algorithm": mm.get("selected"), "n_records": mm.get("n_records"),
                        "n_alloys": mm.get("n_alloys"), "r2": v.get("r2"), "mae": v.get("mae"),
                        "balanced_accuracy": v.get("balanced_accuracy"), "rt_only": t.rt_only, "test_mode": t.test_mode})
    return ok({
        "version": __version__, "elements": periodic_layout(), "featurisable": element_space(), "vocab": P.vocab,
        "targets": targets, "processing_classes": PROCESS_CLASSES, "phase_classes": PHASE_CLASSES,
        "processing_presets": {k: v for k, v in PROCESS_PRESETS.items()},
        "processing_coverage": _coverage(P.meas),
        "calphad": CAL.status(),
        "applications": [{"key": a.key, "name": a.name, "icon": a.icon, "summary": a.summary} for a in SU.APPLICATIONS],
        "descriptors": {k: {"label": v[0], "unit": v[1], "note": v[2]} for k, v in DESCRIPTOR_INFO.items()},
        "training_elements": sorted({e for b in P.bundles.values() for e, f in zip(element_space(), b["domain"].present) if f}),
    })


async def predict(request):
    b = await body(request)
    comps = b.get("compositions") or ([b["composition"]] if "composition" in b else None)
    if not comps:
        raise HTTPException(422, "Provide 'compositions' (list) or 'composition'")
    if len(comps) > 8:
        raise HTTPException(422, "At most 8 compositions per request")
    P = get_predictor()
    processing = _proc(b.get("processing", "CAST"))
    temp = float(b.get("temperature_C", 25))
    explain = bool(b.get("explain", False))
    try:
        res = await run_in_threadpool(P.predict, comps, processing, temp, explain)
    except CompositionError as e:
        raise HTTPException(422, str(e))
    except KeyError as e:
        raise HTTPException(422, f"Unsupported element: {e}")
    if b.get("suitability", True):
        for r, c in zip(res, comps):
            hot = await run_in_threadpool(_hot_strength, P, c, processing)
            r["hot_strength"] = {str(k): v for k, v in hot.items()}
            r["suitability"] = SU.assess(r, hot)
    return ok({"results": res})


async def inverse(request):
    b = await body(request)
    P = get_predictor()
    els = b.get("elements") or []
    space = set(element_space())
    bad = [e for e in els if e not in space]
    if len(els) < 3 or bad:
        raise HTTPException(422, f"Choose at least 3 supported elements. Unsupported: {bad}")
    reqs = [Requirement(r["prop"], r.get("op", ">="), r.get("value")) for r in b.get("requirements", [])]
    for r in reqs:
        base = r.prop.split(":")[0]
        if base not in P.bundles:
            raise HTTPException(422, f"Unknown property {r.prop}")
    pareto = tuple(b.get("pareto") or ("ys_T", "elongation_T"))
    pb = DesignProblem(
        elements=els, requirements=reqs,
        min_frac={k: float(v) / 100 for k, v in (b.get("min_atpct") or {}).items()},
        max_frac={k: float(v) / 100 for k, v in (b.get("max_atpct") or {}).items()},
        n_min=int(b.get("n_min", 4)), n_max=int(b.get("n_max", 6)), processing=_proc(b.get("processing", "CAST")),
        temperature_C=float(b.get("temperature_C", 25)), pareto=pareto, kappa=float(b.get("kappa", 1.0)),
        pop_size=int(min(160, b.get("pop_size", 80))), generations=int(min(80, b.get("generations", 35))),
        seed=int(b.get("seed", 0)), n_results=int(min(20, b.get("n_results", 10))),
        max_density=b.get("max_density"),
    )
    if pb.n_min > len(els):
        pb.n_min = len(els)
    pb.n_max = max(pb.n_min, min(pb.n_max, len(els)))
    res = await run_in_threadpool(Designer(P).run, pb)
    return ok(res)


async def recommend_ep(request):
    b = await body(request)
    P = get_predictor()
    els = b.get("elements") or []
    if len(els) < 3 or any(e not in element_space() for e in els):
        raise HTTPException(422, "Choose at least 3 supported elements")
    obj = b.get("objective", "hardness")
    sec = b.get("secondary") or None
    for t in [obj] + ([sec] if sec else []):
        if t not in P.bundles or TARGETS[t].kind != "regression":
            raise HTTPException(422, f"Unknown objective {t}")
    res = await run_in_threadpool(recommend, P, els, obj, sec, float(b.get("kappa", 1.5)), _proc(b.get("processing", "CAST")),
                                  float(b.get("temperature_C", 25)), int(min(12, b.get("n", 6))), int(min(4000, b.get("n_random", 1500))),
                                  int(b.get("seed", 0)))
    return ok(res)


async def literature(request):
    P = get_predictor()
    q = request.query_params
    els = [e for e in q.get("elements", "").split(",") if e]
    res = LIT.search(P.meas, query=q.get("q", ""), elements=els or None, mode=q.get("mode", "contains"),
                     prop=q.get("prop") or None, doi=q.get("doi") or None, near=q.get("near") or None,
                     max_dist=float(q.get("max_dist", 0.10)), limit=int(q.get("limit", 40)))
    return ok(res)


async def dataset_stats(request):
    P = get_predictor()
    return ok(LIT.stats(P.meas))


async def model_metrics(request):
    P = get_predictor()
    out = dict(P.metrics)
    prev = MODELS / "previous" / "metrics_v1.json"
    if prev.exists():
        pm = json.loads(prev.read_text())
        out["previous"] = {k: v["validation"]["composition_grouped_nested"] for k, v in pm.get("targets", {}).items()}
    bt = MODELS / "blind_test.json"
    if bt.exists():
        out["blind_test"] = json.loads(bt.read_text())
    cd = CAL.TDB_PATH.parent
    if (cd / "ab_test_summary.csv").exists():
        rd = lambda f: json.loads(pd.read_csv(cd / f).to_json(orient="records"))
        out["calphad"] = {"status": CAL.status(), "validation": rd("validation_vs_measured.csv"),
                          "confusion": rd("validation_confusion.csv"), "benchmark": rd("benchmark_alloys.csv"),
                          "ab_test": rd("ab_test_summary.csv")}
    ext = MODELS / "external_validation.json"
    if ext.exists():
        out["external"] = {k: v for k, v in json.loads(ext.read_text()).items() if k != "alloys"}
    return ok(out)


async def model_oof(request):
    key = request.path_params["key"]
    p = MODELS / f"oof_{key}.csv"
    if not p.exists():
        raise HTTPException(404, "unknown model")
    df = pd.read_csv(p)
    return ok({"rows": df.to_dict("records")})


async def importance(request):
    p = MODELS / "global_importance.json"
    return ok(json.loads(p.read_text()) if p.exists() else {})


async def sources(request):
    log = json.loads((PROCESSED / "cleaning_log.json").read_text()) if (PROCESSED / "cleaning_log.json").exists() else {}
    evaluated = json.loads((PROCESSED / "evaluated_sources.json").read_text()) if (PROCESSED / "evaluated_sources.json").exists() else []
    steps = [{k: v for k, v in s.items() if k not in ("rejected", "unparsable_formulas")} for s in log.get("steps", [])]
    return ok({"ingested": [s.__dict__ for s in SOURCES.values()], "element_data": ELEMENT_DATA_CITATIONS,
               "cleaning_steps": steps, "summary": log.get("final"), "evaluated_not_ingested": evaluated,
               "rejected_examples": next((s.get("rejected", [])[:20] for s in log.get("steps", []) if "rejected" in s), [])})


async def report(request):
    b = await body(request)
    P = get_predictor()
    comp = b.get("composition")
    if not comp:
        raise HTTPException(422, "Provide 'composition'")
    processing = _proc(b.get("processing", "CAST"))
    try:
        r = (await run_in_threadpool(P.predict, [comp], processing, float(b.get("temperature_C", 25)), True))[0]
    except CompositionError as e:
        raise HTTPException(422, str(e))
    hot = await run_in_threadpool(_hot_strength, P, comp, processing)
    suit = SU.assess(r, hot)
    pdf = await run_in_threadpool(build_pdf, r, suit, P.metrics)
    fname = f"HEA_report_{r['comp_key'].replace('.', 'p')}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


async def index(request):
    return FileResponse(FRONTEND / "index.html")


async def http_error(request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


async def server_error(request, exc: Exception):
    return JSONResponse({"error": f"{type(exc).__name__}: {exc}"}, status_code=500)


routes = [
    Route("/api/health", health),
    Route("/api/meta", meta),
    Route("/api/predict", predict, methods=["POST"]),
    Route("/api/inverse", inverse, methods=["POST"]),
    Route("/api/recommend", recommend_ep, methods=["POST"]),
    Route("/api/literature", literature),
    Route("/api/dataset/stats", dataset_stats),
    Route("/api/models/metrics", model_metrics),
    Route("/api/models/oof/{key}", model_oof),
    Route("/api/models/importance", importance),
    Route("/api/sources", sources),
    Route("/api/report", report, methods=["POST"]),
    Route("/", index),
    Mount("/assets", StaticFiles(directory=str(FRONTEND / "assets")), name="assets"),
]

app = Starlette(
    routes=routes,
    middleware=[Middleware(GZipMiddleware, minimum_size=1000),
                Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])],
    exception_handlers={HTTPException: http_error, Exception: server_error},
)
_ = Path
