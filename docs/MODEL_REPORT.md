# Model performance report

Generated from `models/metrics.json` (trained 2026-12-03T09:04:58 UTC, seed 0, 8 random-search draws per learner and outer fold, fast mode: 150 trees).

All scores are **out-of-sample for unseen alloys**: nested 5-fold cross-validation with folds grouped by composition (every record of an alloy, from any paper, is in the same fold) and hyper-parameters tuned only inside the training folds.

## Summary

| Property | Records / alloys / papers | Selected learner | MAE | RMSE | R² | within ±10 % | within ±20 % | within abs. tol. | 90 % PI coverage | 95 % PI coverage |
|---|---|---|---|---|---|---|---|---|---|---|
| Vickers hardness (HV) | 1774 / 1252 / 282 | extra_trees | 58.7 | 89.8 | 0.842 | 54 % | 76 % | 60 % (±50) | 89.6 % | 94.8 % |
| Yield strength (tension) (MPa) | 727 / 336 / 187 | extra_trees | 156.6 | 229.3 | 0.590 | 28 % | 50 % | 51 % (±100) | 89.3 % | 94.3 % |
| Ultimate tensile strength (MPa) | 454 / 235 / 128 | extra_trees | 166.4 | 241.0 | 0.441 | 40 % | 63 % | 49 % (±100) | 90.0 % | 95.2 % |
| Tensile elongation (%) | 756 / 342 / 192 | extra_trees | 13.0 | 18.3 | 0.309 | 17 % | 34 % | 33 % (±5) | 90.1 % | 95.4 % |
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

v1: five coarse processing classes. v2: + detailed processing history (route steps, grain size, numeric parameters). v3: + Zenodo processing-parameter dataset (doi:10.5281/zenodo.23199438). v4: + CALPHAD phase inputs for tensile yield strength and elongation (docs/CALPHAD.md); other properties unchanged. Same nested, composition-grouped protocol. Note that v3 is evaluated on a larger tensile dataset, so its scores are not on identical test alloys.

| Property | v1 MAE / R² | v2 MAE / R² | v3 MAE / R² | v4 MAE / R² |
|---|---|---|---|---|
| Vickers hardness (1774 rec.) | 59.7 / 0.837 | 58.7 / 0.842 | 58.7 / 0.842 | 58.7 / 0.842 |
| Yield strength (tension) (727 rec.) | 189.2 / 0.421 | 164.2 / 0.524 | 157.3 / 0.585 | 156.6 / 0.590 |
| Ultimate tensile strength (454 rec.) | 189.1 / 0.314 | 166.4 / 0.441 | 166.4 / 0.441 | 166.4 / 0.441 |
| Tensile elongation (756 rec.) | 13.9 / 0.290 | 13.3 / 0.351 | 13.5 / 0.253 | 13.0 / 0.309 |
| Yield strength (compression) (1384 rec.) | 170.8 / 0.773 | 172.5 / 0.769 | 172.5 / 0.769 | 172.5 / 0.769 |

## External validation (never used for training)

Iowa State MPEA hardness (doi:10.5281/zenodo.7675806): 36 alloys absent from the training data. Hardness MAE 61.9 HV, R² 0.57; measured value inside the 68/90/95 % interval for 69 / 92 / 97 % of alloys. Processing is not reported in this dataset; predictions assume the as-cast route.

## Does the uncertainty rank errors? (risk–coverage)

Out-of-fold predictions sorted by predicted uncertainty; MAE when keeping only the most confident share, compared with keeping a random 80 %.

| Property | 100 % | 90 % | 80 % | 70 % | random 80 % |
|---|---|---|---|---|---|
| Vickers hardness | 58.7 | 51.5 | 47.8 | 43.7 | 58.6 |
| Yield strength (tension) | 156.6 | 142.5 | 124.4 | 115.2 | 155.9 |
| Ultimate tensile strength | 166.4 | 147.0 | 139.1 | 127.2 | 166.7 |
| Tensile elongation | 13.0 | 11.9 | 11.1 | 10.8 | 12.9 |
| Yield strength (compression) | 172.5 | 149.7 | 134.5 | 127.6 | 171.8 |

## Blind test on alloys published after training

3 alloys / 6 measured values (none in the training data). Inside the 90 % interval: 100 %; mean absolute error 14.3 % (signed -14.3 %: systematic under-prediction); phase correct: 100 %.

| Alloy | Property | Measured | Predicted (90 % interval) | Error | Physics estimate |
|---|---|---|---|---|---|
| Ti28V24Nb18Mo15Zr15 | Vickers hardness | 531 HV | 452 (316–588) | -14.9 % |  |
| Ti28V24Nb18Mo15Zr15 | Yield strength (compression) | 1628 MPa | 1457 (1087–1827) | -10.5 % | 1944 MPa |
| Ti24V25Nb25Cr18Al8 | Vickers hardness | 523 HV | 495 (331–659) | -5.3 % |  |
| Ti24V25Nb25Cr18Al8 | Yield strength (compression) | 1492 MPa | 1174 (748–1601) | -21.3 % | 1508 MPa |
| Ti24V18Nb24Mo18Hf16 | Vickers hardness | 552 HV | 471 (344–597) | -14.7 % |  |
| Ti24V18Nb24Mo18Hf16 | Yield strength (compression) | 1689 MPa | 1370 (1015–1725) | -18.9 % | 1684 MPa |

Source: Yuan et al., Front. Mater. 13 (2026), doi:10.3389/fmats.2026.1933571 (vacuum arc melted, as-cast).

## Is ~95 % reliability achieved?

No - not for point predictions, and no such claim is made. What *is* achieved:

* The conformal prediction intervals are **calibrated**: on held-out alloy groups the 95 % interval contains the measured value about 95 % of the time (table above). A user can therefore rely on the *interval* at the stated level, not on the point value.
* Hardness and compressive yield strength reach R² ≈ 0.8 on unseen alloys. Tensile yield strength, UTS and especially elongation are much harder (processing, grain size, defects and test details are only coarsely captured), so their intervals are wide.
* The only test on alloys synthesised after training is the three-alloy blind test above (all inside the 90 % intervals, but biased low). No alloy designed by this platform has been made and tested; a larger prospective test is required before any accuracy claim.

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
| ridge | 206.0 | 276.2 | 0.405 | 34 % | 1 |
| random_forest | 166.2 | 237.5 | 0.560 | 45 % | 25 |
| extra_trees **(selected)** | 156.6 | 229.3 | 0.590 | 50 % | 21 |
| gradient_boosting | 159.2 | 230.5 | 0.586 | 48 % | 59 |
| hist_gradient_boosting | 158.8 | 227.2 | 0.598 | 47 % | 64 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 156.6 | 0.590 |
| unseen papers | 185.7 | 0.481 |
| unseen alloy systems | 187.3 | 0.507 |
| random K-fold (leaky, contrast only) | 131.4 | 0.666 |

Top features by mean |SHAP|: Hot/cold working (113), Annealing (74.2), Elements not in this alloy (53.6), Melting point spread (39), CALPHAD equilibrium phases (26.8), Grain size (26.6), Production route (22.4), Valence electron concentration (19.2)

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
| ridge | 15.7 | 20.5 | 0.125 | 22 % | 1 |
| random_forest | 13.3 | 18.3 | 0.304 | 29 % | 26 |
| extra_trees **(selected)** | 13.0 | 18.3 | 0.309 | 34 % | 22 |
| gradient_boosting | 13.6 | 18.7 | 0.275 | 30 % | 60 |
| hist_gradient_boosting | 13.9 | 19.0 | 0.250 | 29 % | 64 |

Validation-scheme comparison for the selected configuration:

| Split | MAE | R² |
|---|---|---|
| unseen alloys (nested) | 13.0 | 0.309 |
| unseen papers | 14.3 | 0.212 |
| unseen alloy systems | 15.0 | 0.196 |
| random K-fold (leaky, contrast only) | 9.9 | 0.558 |

Top features by mean |SHAP|: CALPHAD equilibrium phases (3.64), Annealing (3.54), Hot/cold working (2.92), Elements not in this alloy (2.35), Grain size (2.14), Melting point spread (1.38), Nb content (1.29), Number of elements (0.956)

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
