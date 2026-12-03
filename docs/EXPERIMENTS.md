# Modelling experiments

All comparisons use 5-fold cross-validation grouped by composition (alloys never seen in training) with the same
Extra-Trees configuration, unless noted. "New alloy systems" groups folds by element set (harder extrapolation).

## 1. Detailed processing history (adopted, v2)

Route steps, grain size and numeric processing parameters vs. five coarse classes:
tensile YS MAE 188 → 165 MPa (R² 0.43 → 0.52), UTS 188 → 167 MPa (0.33 → 0.44); hardness and compressive YS unchanged.

## 2. Zenodo processing-parameter dataset (adopted, v3)

+511 tensile records with homogenisation/cold-rolling/annealing parameters. Nested CV: tensile YS R² 0.52 → 0.59
(MAE 164 → 157 MPa) on a larger set of test alloys. Elongation MAE unchanged (13.3 → 13.5 %), R² 0.35 → 0.25:
the added data come from more labs, and elongation depends strongly on specimen geometry and casting defects
that no dataset records.

Model-selection rule added: among learners within 1 % of the best nested MAE, prefer averaging tree ensembles
(Extra Trees / Random Forest). Gradient boosting had won tensile YS by 0.2 MPa but predicted unphysical values
(20 MPa for Cantor annealed at 1100 °C); Extra Trees cannot leave the range of measured values.

## 3. Physics-based strengthening features (not adopted)

`hea/physics.py`: reduced-form Varvenne–Curtin (FCC) and Maresca–Curtin (BCC) solid-solution strength,
mean shear modulus and Poisson ratio (elastic data cross-checked: Mo shear modulus corrected from 20 to 126 GPa),
shear-modulus mismatch, misfit-volume parameter and a Hall–Petch term d^-1/2.

| Target | current MAE / R² | + physics features | residual on physics estimate | new systems: current → + physics |
|---|---|---|---|---|
| Hardness (HV) | 58.9 / 0.841 | 59.6 / 0.840 | – | 84.8 → 82.7 |
| Tensile YS (MPa) | 158.6 / 0.578 | 157.9 / 0.580 | 177.8 / 0.471 | 191.4 → 192.0 |
| UTS (MPa) | 166.9 / 0.441 | 167.7 / 0.442 | – | 201.4 → 196.5 |
| Elongation (%) | 13.3 / 0.264 | 13.6 / 0.239 | – | 16.0 → 15.9 |
| Compressive YS (MPa) | 172.2 / 0.772 | 174.1 / 0.764 | 183.6 / 0.736 | 221.5 → 221.8 |

Differences are within run-to-run noise and residual learning is worse, so the features are switched off
(`INCLUDE_PHYSICS = False` in `hea/ml/features.py`). The descriptors already used (δ, VEC, ΔH_mix, T_m, …) carry most
of the same information, and the reduced models with elemental (not alloy-specific) volumes are too approximate to
add more. They are shown on the predictor page as an independent physics cross-check: with no fitting, the BCC
estimate gives ~900 MPa for HfNbTaTiZr and ~1000 MPa for MoNbTaW (measured RT yield ≈ 930 and ≈ 1060 MPa), while FCC
alloys containing Al are overestimated because Al's pure-metal volume exaggerates its misfit.

## 4. External validation

36 alloys from the Iowa State dataset (doi:10.5281/zenodo.7675806) that are absent from the training data:
hardness MAE 62 HV; 69 / 92 / 97 % inside the 68 / 90 / 95 % intervals.

## 5. Phase-probability features ("phase-guided" models, not adopted)

Following Yuan et al. (Front. Mater. 2026, doi:10.3389/fmats.2026.1933571), out-of-fold phase probabilities from the
phase classifier were added as property-model inputs (leakage-controlled: the phase model never saw the test alloys;
training rows received inner out-of-fold probabilities).

| Target | current MAE / R² | + phase probabilities |
|---|---|---|
| Hardness | 58.9 HV / 0.841 | 60.7 / 0.833 |
| Tensile YS | 158.6 MPa / 0.578 | 162.4 / 0.568 |
| UTS | 166.9 / 0.441 | 166.9 / 0.447 |
| Elongation | 13.3 % / 0.264 | 13.6 / 0.243 |
| Compressive YS | 172.2 / 0.772 | 177.9 / 0.762 |

No gain. Yuan et al. report ΔR² ≈ +0.01–0.02 on 214–263 records with random splits, and also show that noisy phase
probabilities lower accuracy; with a ~81 % accurate classifier that is what we observe.

## 6. User-supplied datasets (not adopted for training)

* **LLM-extracted HEA database** (Chizhevskiy et al., Sci. Data 2026, doi:10.1038/s41597-026-06930-z; 12,427 rows).
  The authors report 78.3 % phase-identification accuracy in the final table (expert check of 50 papers). On the 87
  alloy–paper pairs shared with our curated data it agrees with the curated phase class 74.7 % of the time
  (curated sources agree with each other 89.8 % of the time for the same alloy in different papers). Too noisy for training.
* **1,200-instance phase spreadsheet** (DOI per row). 120 rows have compositions in the alloy name that disagree with
  the element columns or fractions not summing to 1; 161 have no DOI. Agreement with curated labels: 84.3 % (n = 402).
  Adding the 261 consistent rows for 244 new alloys did not improve the phase classifier
  (balanced accuracy 0.809 → 0.800 on curated labels, grouped CV).
* **Molecular-dynamics dataset** (Gao et al., Phys. Scr. 100, 046013, 2025): simulated FeNiCrCoCu properties;
  excluded by design (simulation, not measurement).

## 7. Blind test on alloys published after training

Three alloys synthesised and tested by Yuan et al. (2026), absent from the training data (10–14 at.% from the nearest
known alloy; one hardness prediction flagged "borderline", the rest "in-domain"). All phases correct, all six measured values inside the 90 % intervals, but a
systematic under-prediction (mean −14 %): hardness −5 to −15 %, compressive YS −11 to −21 %. The physics
solid-solution estimate was closer for compressive YS (mean absolute error ≈ 110 MPa vs ≈ 270 MPa for ML). Three alloys
are not enough to change the model; this is recorded as a lead: tree ensembles cannot extrapolate above the strongest
training alloys, which matters for inverse design of new high-strength alloys.

## 8. Risk–coverage check of the uncertainty

Keeping only the 80 % most confident out-of-fold predictions reduces MAE from 58.7 to 47.8 HV (hardness) and from
172.5 to 134.5 MPa (compressive YS), whereas a random 80 % leaves it unchanged. The uncertainty estimate ranks
prediction reliability correctly.

## Published-model comparison (R²)

| Model | Random split | Unseen alloys | Unseen alloy systems |
|---|---|---|---|
| This project, hardness (1,774 rec.) | 0.853 | 0.842 | 0.748 |
| Yuan et al. 2026, hardness (263 rec.) | 0.881 | 0.816 (composition clusters) | 0.768 |
| This project, compressive YS (1,384 rec.) | 0.847 | 0.769 | 0.681 |
| This project, tensile YS (727 rec.) | 0.667 | 0.585 | 0.502 |
| Yuan et al. 2026, YS tension + compression (214 rec.) | 0.856 | 0.790 | 0.735 |
| Lee et al. 2026, YS (181 rec., Materials 19, 196) | 0.85 | not reported | not reported |

## 9. CALPHAD phase calculations as model inputs (adopted for tensile YS and elongation)

A 15-element CALPHAD database was merged from the open SGTE binary collection (Hallstedt, Calphad 89 (2025) 102833).
Equilibrium phases were calculated with pycalphad for all 1,817 dataset alloys made only of those elements, at
700 °C and 1000 °C, with the melting start in 200 °C steps. Construction and validation are in docs/CALPHAD.md:
- all six benchmark alloys are correct at 1000 °C;
- the calculated phase class agrees with 75.6 % of 1,656 reported microstructures.

**Screening test.** Seven summary inputs were added. Composition-grouped 5-fold CV was repeated three times with ExtraTrees
(`data/calphad/ab_test_summary.csv`):

| Target | without | with CALPHAD | repeats better |
|---|---|---|---|
| Tensile elongation (MAE %) | 13.24 | 12.58 | 3/3 |
| Tensile YS (MAE MPa) | 159.5 | 157.4 | 3/3 |
| Hardness (MAE HV) | 59.1 | 58.7 | 2/3 |
| UTS (MAE MPa) | 168.8 | 167.9 | 2/3 |
| Compressive YS (MAE MPa) | 172.7 | 172.4 | 1/3 |
| Phase (balanced accuracy) | 0.808 | 0.806 | 1/3 |

**Adopted where error fell in all three repeats** (tensile YS and elongation). After full nested CV retraining:

| Target | Nested MAE | R², unseen alloys | R², unseen systems |
|---|---|---|---|
| Tensile YS | 157.3 → 156.6 MPa | 0.585 → 0.590 | 0.502 → 0.507 |
| Elongation | 13.51 → 12.96 % | 0.253 → 0.309 | 0.074 → 0.196 |

The elongation gain on unseen alloy systems is the largest single improvement of any experiment so far. A plausible
reason is that CALPHAD supplies the intermetallic content, which controls ductility, for systems the model has never
seen.

**Fallback.** Each of the two bundles also stores a fallback model without CALPHAD inputs (nested MAE 159.4 MPa and
13.17 %). It is used when CALPHAD values are unavailable for an alloy.
