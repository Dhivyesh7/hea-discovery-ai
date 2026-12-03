# Model performance report

Generated from `models/metrics.json` (trained 2026-12-02T20:16:02 UTC, seed 0, 8 random-search draws per learner and outer fold, fast mode: 150 trees).

All scores are **out-of-sample for unseen alloys**: nested 5-fold cross-validation with folds grouped by composition (every record of an alloy, from any paper, is in the same fold) and hyper-parameters tuned only inside the training folds.

## Summary

| Property | Records / alloys / papers | Selected learner | MAE | RMSE | R² | within ±10 % | within ±20 % | within abs. tol. | 90 % PI coverage | 95 % PI coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| Vickers hardness (HV) | 1774 / 1252 / 282 | extra_trees | 58.7 | 89.8 | 0.842 | 54 % | 76 % | 60 % (±50) | 89.6 % | 94.8 % |
| Yield strength (tension) (MPa) | 727 / 336 / 187 | extra_trees | 157.3 | 230.6 | 0.585 | 28 % | 50 % | 49 % (±100) | 89.1 % | 94.2 % |
| Ultimate tensile strength (MPa) | 454 / 235 / 128 | extra_trees | 166.4 | 241.0 | 0.441 | 40 % | 63 % | 49 % (±100) | 90.0 % | 95.2 % |
| Tensile elongation (%) | 756 / 342 / 192 | extra_trees | 13.5 | 19.0 | 0.253 | 16 % | 33 % | 32 % (±5) | 89.6 % | 95.2 % |
| Yield strength (compression) (MPa) | 1384 / 626 / 205 | extra_trees | 172.5 | 267.5 | 0.769 | 40 % | 61 % | 61 % (±150) | 90.0 % | 94.9 % |

**Phase classifier** (extra_trees, 2116 observations of 1657 alloys): accuracy 0.835, balanced accuracy 0.809, macro-F1 0.792. The empirical VEC rule on the same data: balanced accuracy 0.601.

Confusion matrix (rows = reported, columns = predicted; FCC, BCC, FCC+BCC, IM-containing):

```
  350      1     23     35
    6    781     19     72
   23      1    114     23
   55     48     43    522
```

## Model versions

v1: five coarse processing classes. v2: + detailed processing history (route steps, grain size, numeric parameters). v3: + Zenodo processing-parameter dataset (doi:10.5281/zenodo.23199438). Same nested, composition-grouped protocol. Note that v3 is evaluated on a larger tensile dataset, so its scores are not on identical test alloys.

| Property | v1 MAE / R² | v2 MAE / R² | v3 MAE / R² |
|---|---|---|---|
| Vickers hardness (1774 rec.) | 59.7 / 0.837 | 58.7 / 0.842 | 58.7 / 0.842 |
| Yield strength (tension) (727 rec.) | 189.2 / 0.421 | 164.2 / 0.524 | 157.3 / 0.585 |
| Ultimate tensile strength (454 rec.) | 189.1 / 0.314 | 166.4 / 0.441 | 166.4 / 0.441 |
| Tensile elongation (756 rec.) | 13.9 / 0.290 | 13.3 / 0.351 | 13.5 / 0.253 |
| Yield strength (compression) (1384 rec.) | 170.8 / 0.773 | 172.5 / 0.769 | 172.5 / 0.769 |

## External validation (never used for training)

Iowa State MPEA hardness (doi:10.5281/zenodo.7675806): 36 alloys absent from the training data. Hardness MAE 61.9 HV, R² 0.57; measured value inside the 68/90/95 % interval for 69 / 92 / 97 % of alloys. Processing is not reported in this dataset; predictions assume the as-cast route.

## Is ~95 % reliability achieved?

No - not for point predictions, and no such claim is made. What *is* achieved:

* The conformal prediction intervals are **calibrated**: on held-out alloy groups the 95 % interval contains the measured value about 95 % of the time (table above). A user can therefore rely on the *interval* at the stated level, not on the point value.
* Hardness and compressive yield strength reach R² ≈ 0.8 on unseen alloys. Tensile yield strength, UTS and especially elongation are much harder (processing, grain size, defects and test details are only coarsely captured), so their intervals are wide.
* No independent experimental validation (alloys synthesised after model training) has been performed yet. That is required before any accuracy claim.

### Measurement-scatter context

Repeated measurements of the *same* composition with the *same* processing class already disagree, which bounds achievable accuracy:

| Property | groups with repeats | mean abs. deviation from group mean | within ±10 % of group mean |
|---|---|---|---|
| Vickers hardness | 127 | 46.8 HV | 55 % |
| Yield strength (tension) | 108 | 181.5 MPa | 25 % |
| Ultimate tensile strength | 70 | 130.7 MPa | 47 % |
| Tensile elongation | 110 | 10.4 % | 26 % |
| Yield strength (compression) | 102 | 74.3 MPa | 79 % |

## Learner comparison (nested CV, unseen alloys)

### Vickers hardness

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 99.8 | 135.2 | 0.642 | 57 % | 1 |
| random_forest | 66.2 | 97.3 | 0.814 | 73 % | 52 |
| extra_trees **(selected)** | 58.7 | 89.8 | 0.842 | 76 % | 39 |
| gradient_boosting | 65.5 | 95.5 | 0.821 | 74 % | 142 |
| hist_gradient_boosting | 63.5 | 94.0 | 0.827 | 76 % | 95 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 58.7 | 0.842 |
| unseen papers | 92.9 | 0.649 |
| unseen alloy systems | 83.8 | 0.748 |
| random K-fold (leaky, contrast only) | 53.8 | 0.853 |

Top features by mean |SHAP|: Elements not in this alloy (34.6), Valence electron concentration (30), Mixing enthalpy ΔH_mix (19.3), Melting point spread (19), Λ parameter (10.7), VEC spread (9.86), Production route (8.8), Ω parameter (8.38)

### Yield strength (tension)

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 209.3 | 277.8 | 0.398 | 33 % | 1 |
| random_forest | 167.5 | 239.1 | 0.555 | 45 % | 27 |
| extra_trees **(selected)** | 157.3 | 230.6 | 0.585 | 50 % | 22 |
| gradient_boosting | 157.1 | 230.8 | 0.585 | 49 % | 58 |
| hist_gradient_boosting | 158.8 | 230.0 | 0.588 | 46 % | 62 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 157.3 | 0.585 |
| unseen papers | 186.2 | 0.480 |
| unseen alloy systems | 191.6 | 0.502 |
| random K-fold (leaky, contrast only) | 132.4 | 0.667 |

Top features by mean |SHAP|: Hot/cold working (112), Annealing (74.6), Elements not in this alloy (57.1), Melting point spread (33.9), Valence electron concentration (27.5), Grain size (25.2), Production route (24.1), Ti content (14.2)

### Ultimate tensile strength

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 228.1 | 364.5 | -0.279 | 47 % | 1 |
| random_forest | 178.1 | 250.2 | 0.397 | 59 % | 23 |
| extra_trees **(selected)** | 166.4 | 241.0 | 0.441 | 63 % | 18 |
| gradient_boosting | 177.8 | 247.6 | 0.410 | 60 % | 37 |
| hist_gradient_boosting | 175.6 | 246.8 | 0.413 | 60 % | 44 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 166.4 | 0.441 |
| unseen papers | 205.4 | 0.315 |
| unseen alloy systems | 199.4 | 0.325 |
| random K-fold (leaky, contrast only) | 143.3 | 0.549 |

Top features by mean |SHAP|: Production route (67.6), Hot/cold working (40.6), Λ parameter (30.2), Grain size (29.7), Melting point spread (26.2), Elements not in this alloy (20.7), Atomic size difference δ (11.7), Annealing (9.78)

### Tensile elongation

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 16.0 | 20.9 | 0.092 | 23 % | 1 |
| random_forest | 13.9 | 18.9 | 0.260 | 27 % | 30 |
| extra_trees **(selected)** | 13.5 | 19.0 | 0.253 | 33 % | 24 |
| gradient_boosting | 13.7 | 19.2 | 0.237 | 30 % | 61 |
| hist_gradient_boosting | 14.3 | 19.8 | 0.187 | 30 % | 71 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 13.5 | 0.253 |
| unseen papers | 14.3 | 0.205 |
| unseen alloy systems | 16.1 | 0.074 |
| random K-fold (leaky, contrast only) | 9.9 | 0.555 |

Top features by mean |SHAP|: Annealing (3.83), Hot/cold working (2.98), Elements not in this alloy (2.31), Melting point spread (2.11), Grain size (2.04), Valence electron concentration (1.12), Nb content (0.985), Number of elements (0.942)

### Yield strength (compression)

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 252.8 | 348.3 | 0.608 | 45 % | 1 |
| random_forest | 184.1 | 275.8 | 0.754 | 57 % | 41 |
| extra_trees **(selected)** | 172.5 | 267.5 | 0.769 | 61 % | 31 |
| gradient_boosting | 186.9 | 276.6 | 0.753 | 56 % | 97 |
| hist_gradient_boosting | 183.2 | 281.4 | 0.744 | 57 % | 91 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 172.5 | 0.769 |
| unseen papers | 230.2 | 0.625 |
| unseen alloy systems | 219.4 | 0.681 |
| random K-fold (leaky, contrast only) | 133.7 | 0.847 |

Top features by mean |SHAP|: Test temperature (345), Elements not in this alloy (52.4), Valence electron concentration (34.9), Production route (34.4), Mixing enthalpy ΔH_mix (33.5), Mixing entropy (30.1), Electronegativity difference Δχ (27.3), Mo content (23.4)

### Phase class

| Learner | balanced acc. | accuracy | macro F1 |
|---|---|---|---|
| logistic | 0.733 | 0.750 | 0.694 |
| random_forest | 0.803 | 0.825 | 0.783 |
| extra_trees **(selected)** | 0.809 | 0.835 | 0.792 |
| hist_gradient_boosting | 0.779 | 0.829 | 0.775 |

Top features by mean |SHAP|: Valence electron concentration (0.0742), Elements not in this alloy (0.0644), Mean melting point (0.0359), VEC spread (0.0288), Production route (0.0177), Nb content (0.0158), Mean metallic radius (0.0147), Cr content (0.0143)


## Notes

* XGBoost, LightGBM and CatBoost are supported by `hea/ml/models.py` and are included automatically when installed (`pip install -r requirements-optional.txt`). They were **not** available in the environment that produced this report, so they do not appear above.
* SHAP values were computed with the built-in Monte-Carlo permutation estimator; with the `shap` package installed, TreeSHAP is used automatically.
* Retrain with `python scripts/train_models.py` after adding data; this report is regenerated automatically.
