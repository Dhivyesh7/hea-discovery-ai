# Model performance report

Generated from `models/metrics.json` (trained 2026-12-02T18:22:01 UTC, seed 0, 8 random-search draws per learner and outer fold, fast mode: 150 trees).

All scores are **out-of-sample for unseen alloys**: nested 5-fold cross-validation with folds grouped by composition (every record of an alloy, from any paper, is in the same fold) and hyper-parameters tuned only inside the training folds.

## Summary

| Property | Records / alloys / papers | Selected learner | MAE | RMSE | R² | within ±10 % | within ±20 % | within abs. tol. | 90 % PI coverage | 95 % PI coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| Vickers hardness (HV) | 1774 / 1252 / 282 | extra_trees | 58.7 | 89.8 | 0.842 | 54 % | 76 % | 60 % (±50) | 89.6 % | 94.8 % |
| Yield strength (tension) (MPa) | 485 / 240 / 131 | extra_trees | 164.2 | 247.0 | 0.524 | 31 % | 51 % | 50 % (±100) | 88.9 % | 94.5 % |
| Ultimate tensile strength (MPa) | 454 / 235 / 128 | extra_trees | 166.4 | 241.0 | 0.441 | 40 % | 63 % | 49 % (±100) | 90.0 % | 95.2 % |
| Tensile elongation (%) | 487 / 236 / 128 | extra_trees | 13.3 | 18.2 | 0.351 | 16 % | 30 % | 28 % (±5) | 90.2 % | 95.0 % |
| Yield strength (compression) (MPa) | 1384 / 626 / 205 | extra_trees | 172.5 | 267.5 | 0.769 | 40 % | 61 % | 61 % (±150) | 90.0 % | 94.9 % |

**Phase classifier** (extra_trees, 2116 observations of 1657 alloys): accuracy 0.835, balanced accuracy 0.809, macro-F1 0.792. The empirical VEC rule on the same data: balanced accuracy 0.601.

Confusion matrix (rows = reported, columns = predicted; FCC, BCC, FCC+BCC, IM-containing):

```
  350      1     23     35
    6    781     19     72
   23      1    114     23
   55     48     43    522
```

## Effect of the detailed processing-history inputs (v1 → v2)

v1 used five coarse processing classes; v2 adds route steps (homogenise, hot/cold work, anneal, age, HIP, quench), grain size and numeric processing parameters where reported. Same nested, composition-grouped protocol.

| Property | v1 MAE | v2 MAE | v1 R² | v2 R² |
|---|---|---|---|---|
| Vickers hardness | 59.7 | 58.7 | 0.837 | 0.842 |
| Yield strength (tension) | 189.2 | 164.2 | 0.421 | 0.524 |
| Ultimate tensile strength | 189.1 | 166.4 | 0.314 | 0.441 |
| Tensile elongation | 13.9 | 13.3 | 0.290 | 0.351 |
| Yield strength (compression) | 170.8 | 172.5 | 0.773 | 0.769 |
| Phase (balanced accuracy) | 0.799 | 0.809 | | |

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
| Yield strength (tension) | 72 | 166.1 MPa | 26 % |
| Ultimate tensile strength | 70 | 130.7 MPa | 47 % |
| Tensile elongation | 72 | 10.4 % | 29 % |
| Yield strength (compression) | 102 | 74.3 MPa | 79 % |

## Learner comparison (nested CV, unseen alloys)

### Vickers hardness

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 99.8 | 135.2 | 0.642 | 57 % | 1 |
| random_forest | 66.2 | 97.3 | 0.814 | 73 % | 50 |
| extra_trees **(selected)** | 58.7 | 89.8 | 0.842 | 76 % | 37 |
| gradient_boosting | 65.5 | 95.5 | 0.821 | 74 % | 141 |
| hist_gradient_boosting | 63.5 | 94.0 | 0.827 | 76 % | 94 |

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
| ridge | 203.7 | 278.8 | 0.394 | 35 % | 0 |
| random_forest | 179.9 | 257.1 | 0.484 | 45 % | 24 |
| extra_trees **(selected)** | 164.2 | 247.0 | 0.524 | 51 % | 17 |
| gradient_boosting | 177.5 | 254.7 | 0.494 | 46 % | 38 |
| hist_gradient_boosting | 170.9 | 247.7 | 0.521 | 46 % | 41 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 164.2 | 0.524 |
| unseen papers | 198.4 | 0.432 |
| unseen alloy systems | 183.9 | 0.484 |
| random K-fold (leaky, contrast only) | 147.7 | 0.588 |

Top features by mean |SHAP|: Production route (62.3), Grain size (60.1), Hot/cold working (37.4), Melting point spread (33.2), Elements not in this alloy (32.4), Annealing (16), Valence electron concentration (15.5), Λ parameter (11.7)

### Ultimate tensile strength

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 228.1 | 364.5 | -0.279 | 47 % | 0 |
| random_forest | 178.1 | 250.2 | 0.397 | 59 % | 21 |
| extra_trees **(selected)** | 166.4 | 241.0 | 0.441 | 63 % | 18 |
| gradient_boosting | 177.8 | 247.6 | 0.410 | 60 % | 35 |
| hist_gradient_boosting | 175.6 | 246.8 | 0.413 | 60 % | 45 |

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
| ridge | 15.8 | 21.0 | 0.134 | 22 % | 0 |
| random_forest | 14.2 | 19.0 | 0.290 | 27 % | 21 |
| extra_trees **(selected)** | 13.3 | 18.2 | 0.351 | 30 % | 17 |
| gradient_boosting | 14.7 | 20.1 | 0.201 | 26 % | 38 |
| hist_gradient_boosting | 14.9 | 19.8 | 0.227 | 28 % | 51 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 13.3 | 0.351 |
| unseen papers | 15.5 | 0.146 |
| unseen alloy systems | 15.6 | 0.154 |
| random K-fold (leaky, contrast only) | 10.8 | 0.539 |

Top features by mean |SHAP|: Grain size (3.61), Elements not in this alloy (2.57), Production route (1.94), Nb content (1.27), Smallest fraction (1.12), Melting point spread (0.926), Valence electron concentration (0.921), VEC spread (0.847)

### Yield strength (compression)

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 252.8 | 348.3 | 0.608 | 45 % | 1 |
| random_forest | 184.1 | 275.8 | 0.754 | 57 % | 42 |
| extra_trees **(selected)** | 172.5 | 267.5 | 0.769 | 61 % | 31 |
| gradient_boosting | 186.9 | 276.6 | 0.753 | 56 % | 99 |
| hist_gradient_boosting | 183.2 | 281.4 | 0.744 | 57 % | 87 |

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
