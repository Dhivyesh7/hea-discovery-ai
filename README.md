# HEA Discovery AI
### Discover. Predict. Optimize. Engineer.

A research platform for high-entropy / multi-principal-element alloys (HEAs/MPEAs). It learns from curated published experiments to:

* **predict** hardness, tensile yield strength, UTS, elongation, compressive yield strength (vs. temperature) and phase class from composition **and processing history** (route, homogenisation, hot/cold work and reduction, annealing temperature/time, ageing, HIP, cooling, grain size), each with a calibrated uncertainty interval and an applicability-domain check;
* **explain** every prediction with SHAP and show the published measurements of the same or similar alloys, with DOIs;
* **screen applications** transparently (aerospace, automotive, high-temperature, wear, energy, marine, cryogenic, biomedical), listing the evidence that is still missing;
* **design alloys inversely** from property requirements with an uncertainty-aware NSGA-II and a Pareto frontier;
* **recommend the next experiment** by balancing predicted performance against model uncertainty (active learning);
* **document itself**: dataset statistics, sources, cleaning log and an honest model-performance report.

Every value in the interface is labelled as a *published measurement*, an *ML prediction* or a *hypothetical alloy*. Nothing is presented as industrially qualified.

---

## Results at a glance

Nested cross-validation on **unseen alloys** (folds grouped by composition; hyper-parameters tuned only on training folds). v1 = five coarse processing classes; current = detailed processing history + the Zenodo processing-parameter dataset. External check on 36 never-seen alloys from an independent dataset (doi:10.5281/zenodo.7675806): hardness MAE 62 HV, 92 % inside the 90 % interval. Full tables are in [`docs/MODEL_REPORT.md`](docs/MODEL_REPORT.md), which `scripts/postprocess_models.py` regenerates.

| Property | Data (records / alloys / papers) | Model | R² | MAE |
|---|---|---|---|---|
| Vickers hardness | 1774 / 1252 / 282 | Extra Trees | 0.84 | 59 HV |
| Yield strength, compression (−196…1600 °C) | 1384 / 626 / 205 | Extra Trees | 0.77 | 173 MPa |
| Yield strength, tension (RT) | 727 / 336 / 187 | Extra Trees | 0.59 (v1: 0.42) | 157 MPa (v1: 189) |
| UTS (RT) | 454 / 235 / 128 | Extra Trees | 0.44 (v1: 0.31) | 166 MPa (v1: 189) |
| Elongation (RT) | 756 / 342 / 192 | Extra Trees | 0.25 (v1: 0.29) | 13.5 % (v1: 13.9) |
| Phase (FCC / BCC / FCC+BCC / IM) | 2116 / 1657 / 467 | Extra Trees | balanced acc. 0.81 (VEC rule: 0.60) | – |

**About the 95 % goal.** Repeated measurements of the *same* alloy with the *same* processing class already scatter by 47 HV (hardness) and 166 MPa (tensile YS) on average, comparable to the model errors, so the literature data themselves cap achievable accuracy at this level of processing detail. Point predictions do not reach 95 % reliability, and the project does not claim they do. The conformal prediction intervals *are* calibrated: on held-out alloys the 90 % and 95 % intervals contain the measured value at close to the stated rates. Tensile properties are limited by information the literature data do not capture (grain size, thermomechanical history, defects). Independent experimental validation has not been performed; the Next-experiment page is designed to plan it.

### Screenshots

| Dashboard | Alloy predictor | Inverse design |
|---|---|---|
| ![Dashboard](docs/screenshots/home.png) | ![Predictor](docs/screenshots/predict.png) | ![Inverse design](docs/screenshots/design.png) |
| **Model performance** | **Application suitability** | **Comparison** |
| ![Models](docs/screenshots/models.png) | ![Applications](docs/screenshots/applications.png) | ![Compare](docs/screenshots/compare.png) |

Sanity checks the models pass without being told: the Cantor alloy (CoCrFeMnNi) ranks first for cryogenic service, HfNbTaTiZr scores highest for biomedical screening, hardness rises with Al in Al<sub>x</sub>CoCrFeNi, and the inverse design for YS ≥ 800 MPa / UTS ≥ 1000 MPa / elongation ≥ 15 % (wrought) converges within 2 at.% of the published eutectic alloy AlCoCrFeNi<sub>2.1</sub>.

---

### CALPHAD phase calculations (v4)

The app includes an open 15-element CALPHAD database (`data/calphad/hea_core.tdb`), built from the SGTE binary
collection (Hallstedt, *Calphad* 2025, CC BY). Equilibrium phases at 700 °C and 1000 °C are pre-computed for
1,817 dataset alloys.

- **Validation.** Six of six well-known alloys are correct. The calculated phase class agrees with 75.6 % of
  reported microstructures.
- **Use in the models.** Error fell in every repeat for tensile yield strength and elongation, so these two models
  use the results as inputs. Elongation R² on unseen alloy systems rose from 0.07 to 0.20. Details are in
  docs/CALPHAD.md.
- **Live calculations (optional).** To calculate new alloys live in the predictor, run
  `pip install -r requirements-calphad.txt`.

## Quick start

```bash
git clone <your-fork-url> hea-discovery-ai && cd hea-discovery-ai
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn api.app:app --port 8000                        # trained models and processed data are included
# open http://localhost:8000
```

Optional extras (XGBoost, LightGBM, CatBoost, exact TreeSHAP): `pip install -r requirements-optional.txt`, then retrain. They join the model comparison automatically.

### Rebuild everything from the sources

```bash
python scripts/build_dataset.py          # git-clones the sources into data/raw, cleans and merges -> data/processed
python scripts/train_models.py --fast    # nested grouped CV for 5-6 learners x 6 targets (~1 h on 2 CPU cores)
                                         # also writes models/global_importance.json and docs/MODEL_REPORT.md
python -m pytest -q
```

To add the Zenodo processing-parameter dataset (doi:10.5281/zenodo.23199438, CC BY 4.0), download `training_dataset_aggregated.csv` into `data/raw/zenodo_23199438/`, then run `python scripts/build_dataset.py --no-fetch` and retrain.

To add your own lab results, copy `data/raw/manual/TEMPLATE.csv` to a new CSV in the same folder, fill it in, then rerun the two scripts.

---

## Project layout

```
hea/                          Python package (all scientific logic)
  composition.py              formula parsing, validation, normalisation, canonical keys
  elements.py                 elemental data access (Magpie, Miracle radii, Takeuchi-Inoue ΔH)
  descriptors.py              vectorised HEA descriptors (δ, ΔS_mix, ΔH_mix, Δχ, VEC, T_m, Ω, Λ, density, HHI)
  resources/                  element + binary mixing-enthalpy tables (built by scripts/build_element_table.py)
  data/sources.py             source registry and git-based collector with provenance manifest
  data/processing.py          harmonisation of processing routes and phases
  data/build.py               cleaning, unit conversion, tension/compression separation, de-duplication
  ml/targets.py               target definitions
  ml/features.py              feature matrices (element fractions + descriptors + processing + temperature)
  ml/models.py                candidate learners and search spaces (sklearn; XGB/LGBM/CatBoost if installed)
  ml/train.py                 nested grouped CV, model selection, final fit, extra validation schemes
  ml/uncertainty.py           ensemble spread + normalised split-conformal calibration and coverage checks
  ml/applicability.py         applicability domain (element coverage, composition and descriptor distance)
  ml/explain.py               SHAP (TreeSHAP if `shap` installed, else exact-in-expectation permutation estimator)
  services/predictor.py       prediction service (intervals, trust levels, evidence lookup, similar alloys)
  services/suitability.py     application-suitability engine (see docs/SUITABILITY.md)
  services/inverse.py         constrained, uncertainty-aware NSGA-II inverse design
  services/recommend.py       experimental recommendation (UCB acquisition with domain weighting)
  services/literature.py      literature search and dataset statistics
  services/report.py          PDF report (ReportLab + Matplotlib)
api/app.py                    Starlette ASGI app: JSON API + static frontend
frontend/                     no-build single-page app (ES modules, SVG charts, interactive periodic table)
scripts/                      build_element_table.py, build_dataset.py, train_models.py, postprocess_models.py
data/raw/                     cloned sources (git-ignored) + manual/ lab data
data/processed/               measurements.csv, cleaning_log.json, evaluated_sources.json
models/                       *.joblib bundles, metrics.json, oof_*.csv (out-of-fold predictions), global_importance.json
docs/                         DATASET.md, MODEL_REPORT.md, SUITABILITY.md, DEPLOYMENT.md
tests/                        unit + API integration tests
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | liveness + loaded models |
| GET | `/api/meta` | periodic-table layout, targets with CV scores, processing classes, applications |
| POST | `/api/predict` | `{"compositions": ["AlCoCrFeNi", {"Ti": 30, "Zr": 30, "Hf": 16, "Nb": 24}], "processing": "CAST", "temperature_C": 25, "explain": true}` |
| POST | `/api/inverse` | `{"elements": [...], "requirements": [{"prop": "ys_T", "op": ">=", "value": 800}, {"prop": "hardness", "op": "max"}], "pareto": ["ys_T", "elongation_T"], ...}` |
| POST | `/api/recommend` | `{"elements": [...], "objective": "hardness", "secondary": "elongation_T", "kappa": 1.5}` |
| GET | `/api/literature` | `?elements=Co,Cr,Fe,Mn,Ni&mode=exact`, `?near=AlCoCrFeNi`, `?q=title words`, `?prop=ys_T` |
| GET | `/api/dataset/stats`, `/api/sources`, `/api/models/metrics`, `/api/models/oof/{key}`, `/api/models/importance` | dashboards |
| POST | `/api/report` | `{"composition": ...}` → PDF |

## Technology choices

* **Backend:** Python, scikit-learn, Starlette (the ASGI toolkit FastAPI is built on) served by Uvicorn. Starlette was used because the build environment could not install FastAPI; the endpoints map one-to-one onto FastAPI routes if you prefer it.
* **Frontend:** framework-free ES modules and hand-written SVG charts. No Node build step, so the app deploys as one Python service. The UI is organised by the tagline (Discover / Predict / Optimize / Engineer). A colour code separates measured, predicted and hypothetical values throughout.

## Testing

`python -m pytest -q` runs unit tests and API tests. The unit tests cover formula parsing, descriptor values against published numbers, label harmonisation, unit conversion, conformal coverage on synthetic data, and the SHAP estimator against exact Shapley values. The API tests (skipped if models are absent) cover prediction, the domain flag, input validation, the Al-in-AlCoCrFeNi hardness trend, inverse design, recommendation, literature search, PDF generation and static serving.

## Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): Docker, Render (`render.yaml`), Railway/Heroku (`Procfile`), Hugging Face Spaces, and GitHub Actions CI (`.github/workflows/ci.yml`).

## Data licences and citation

Training data: Borg et al., Sci. Data 7, 430 (2020), doi:10.1038/s41597-020-00768-9 (Apache-2.0), and the ULTERA community contributions by A.M. Krajewski (LGPL-3.0). Elemental data: Magpie (Ward et al. 2016) via matminer (BSD), Miracle et al. 2010 radii, Takeuchi & Inoue 2005 mixing enthalpies, Gaultois et al. 2013 HHI. Please cite the original papers (DOIs are attached to every record) when you use the data.
