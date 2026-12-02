# Model performance report

Generated from `models/metrics.json` (trained 2026-12-02T14:05:06 UTC, seed 0, 8 random-search draws per learner and outer fold, fast mode: 150 trees).

All scores are **out-of-sample for unseen alloys**: nested 5-fold cross-validation with folds grouped by composition (every record of an alloy, from any paper, is in the same fold) and hyper-parameters tuned only inside the training folds.

## Summary

| Property | Records / alloys / papers | Selected learner | MAE | RMSE | R² | within ±10 % | within ±20 % | within abs. tol. | 90 % PI coverage | 95 % PI coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| Vickers hardness (HV) | 1774 / 1252 / 282 | extra_trees | 59.7 | 91.3 | 0.837 | 55 % | 76 % | 59 % (±50) | 89.7 % | 94.8 % |
| Yield strength (tension) (MPa) | 485 / 240 / 131 | extra_trees | 189.2 | 272.4 | 0.421 | 26 % | 42 % | 43 % (±100) | 89.5 % | 94.7 % |
| Ultimate tensile strength (MPa) | 454 / 235 / 128 | extra_trees | 189.1 | 266.9 | 0.314 | 34 % | 57 % | 42 % (±100) | 88.2 % | 95.5 % |
| Tensile elongation (%) | 487 / 236 / 128 | extra_trees | 13.9 | 19.0 | 0.290 | 15 % | 31 % | 28 % (±5) | 90.6 % | 95.3 % |
| Yield strength (compression) (MPa) | 1384 / 626 / 205 | extra_trees | 170.8 | 265.1 | 0.773 | 40 % | 60 % | 62 % (±150) | 89.8 % | 94.7 % |

**Phase classifier** (random_forest, 2116 observations of 1657 alloys): accuracy 0.828, balanced accuracy 0.799, macro-F1 0.785. The empirical VEC rule on the same data: balanced accuracy 0.601.

Confusion matrix (rows = reported, columns = predicted; FCC, BCC, FCC+BCC, IM-containing):

```
  349      2     25     33
    7    774     15     82
   23      1    110     27
   61     49     39    519
```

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
| ridge | 99.8 | 134.7 | 0.644 | 57 % | 1 |
| random_forest | 66.0 | 96.8 | 0.816 | 73 % | 47 |
| extra_trees **(selected)** | 59.7 | 91.3 | 0.837 | 76 % | 32 |
| gradient_boosting | 66.2 | 96.5 | 0.817 | 73 % | 140 |
| hist_gradient_boosting | 65.1 | 95.9 | 0.820 | 75 % | 94 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 59.7 | 0.837 |
| unseen papers | 91.4 | 0.658 |
| unseen alloy systems | 81.7 | 0.756 |
| random K-fold (leaky, contrast only) | 54.1 | 0.848 |

Top features by mean |SHAP|: Valence electron concentration (34.3), Elements not in this alloy (33.6), Mixing enthalpy ΔH_mix (21.3), Melting point spread (16.5), VEC spread (11.3), Al content (9.85), Λ parameter (9.81), Atomic size difference δ (9.13)

### Yield strength (tension)

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 214.9 | 287.6 | 0.354 | 32 % | 0 |
| random_forest | 201.1 | 280.4 | 0.387 | 40 % | 20 |
| extra_trees **(selected)** | 189.2 | 272.4 | 0.421 | 42 % | 15 |
| gradient_boosting | 201.4 | 283.7 | 0.372 | 42 % | 36 |
| hist_gradient_boosting | 203.8 | 283.5 | 0.373 | 39 % | 43 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 189.2 | 0.421 |
| unseen papers | 212.8 | 0.376 |
| unseen alloy systems | 197.1 | 0.442 |
| random K-fold (leaky, contrast only) | 172.0 | 0.509 |

Top features by mean |SHAP|: Processing route (80.8), Elements not in this alloy (41.3), Melting point spread (28.1), Valence electron concentration (15), Ti content (13.6), VEC spread (12.5), Fe content (11.9), Λ parameter (11)

### Ultimate tensile strength

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 231.8 | 341.4 | -0.122 | 48 % | 1 |
| random_forest | 192.9 | 268.9 | 0.304 | 55 % | 20 |
| extra_trees **(selected)** | 189.1 | 266.9 | 0.314 | 57 % | 16 |
| gradient_boosting | 189.1 | 266.1 | 0.318 | 57 % | 36 |
| hist_gradient_boosting | 203.6 | 282.2 | 0.233 | 53 % | 38 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 189.1 | 0.314 |
| unseen papers | 208.8 | 0.289 |
| unseen alloy systems | 203.1 | 0.279 |
| random K-fold (leaky, contrast only) | 157.3 | 0.508 |

Top features by mean |SHAP|: Processing route (82.1), Melting point spread (36.5), Elements not in this alloy (29.1), Λ parameter (27.6), Atomic size difference δ (14), Number of elements (13), Ti content (12.1), VEC spread (9.6)

### Tensile elongation

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 15.9 | 21.1 | 0.125 | 21 % | 0 |
| random_forest | 14.6 | 19.5 | 0.254 | 24 % | 20 |
| extra_trees **(selected)** | 13.9 | 19.0 | 0.290 | 31 % | 15 |
| gradient_boosting | 15.1 | 20.5 | 0.172 | 26 % | 35 |
| hist_gradient_boosting | 15.9 | 21.1 | 0.121 | 25 % | 43 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 13.9 | 0.290 |
| unseen papers | 15.9 | 0.147 |
| unseen alloy systems | 15.7 | 0.155 |
| random K-fold (leaky, contrast only) | 12.4 | 0.422 |

Top features by mean |SHAP|: Elements not in this alloy (2.18), Processing route (2.16), Melting point spread (1.34), Mixing entropy (1.21), Nb content (1.15), Valence electron concentration (1.15), Smallest fraction (1.11), VEC spread (0.921)

### Yield strength (compression)

| Learner | MAE | RMSE | R² | within ±20 % | time (s) |
|---|---|---|---|---|---|
| ridge | 252.7 | 350.2 | 0.604 | 45 % | 1 |
| random_forest | 185.6 | 277.4 | 0.751 | 56 % | 41 |
| extra_trees **(selected)** | 170.8 | 265.1 | 0.773 | 60 % | 29 |
| gradient_boosting | 189.7 | 280.6 | 0.746 | 55 % | 96 |
| hist_gradient_boosting | 182.7 | 280.2 | 0.747 | 58 % | 88 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 170.8 | 0.773 |
| unseen papers | 224.3 | 0.636 |
| unseen alloy systems | 222.1 | 0.679 |
| random K-fold (leaky, contrast only) | 134.6 | 0.838 |

Top features by mean |SHAP|: Test temperature (355), Elements not in this alloy (53.5), Valence electron concentration (33.8), Mixing entropy (32.3), Mixing enthalpy ΔH_mix (30.6), Electronegativity difference Δχ (26.8), Processing route (26.8), Melting point spread (25)

### Phase class

| Learner | balanced acc. | accuracy | macro F1 |
|---|---|---|---|
| logistic | 0.739 | 0.761 | 0.700 |
| random_forest **(selected)** | 0.799 | 0.828 | 0.785 |
| extra_trees | 0.797 | 0.833 | 0.786 |
| hist_gradient_boosting | 0.782 | 0.827 | 0.778 |

Top features by mean |SHAP|: Valence electron concentration (0.155), Elements not in this alloy (0.0416), Mean melting point (0.0339), Mean metallic radius (0.0274), Estimated density (0.0255), VEC spread (0.0225), Cr content (0.0155), Nb content (0.0142)


## Notes

* XGBoost, LightGBM and CatBoost are supported by `hea/ml/models.py` and are included automatically when installed (`pip install -r requirements-optional.txt`). They were **not** available in the environment that produced this report, so they do not appear above.
* SHAP values were computed with the built-in Monte-Carlo permutation estimator; with the `shap` package installed, TreeSHAP is used automatically.
* Retrain with `python scripts/train_models.py` after adding data; this report is regenerated automatically.
