# CALPHAD phase calculations

HEA Discovery AI calculates equilibrium phases with an open thermodynamic database. It builds the database from:

- **The SGTE collection of binary datasets.** B. Hallstedt, *Calphad* 89 (2025) 102833, doi:10.1016/j.calphad.2025.102833, open access, CC BY 4.0.
- **The SGTE unary 5.0 element data**, supplied with that paper.

The calculations use [pycalphad](https://pycalphad.org) 0.12.

## What is in the database

| | |
|---|---|
| Elements | Al Co Cr Cu Fe Mn Ni Ti V Zr Nb Mo Hf Ta W (15) |
| Element pairs | all 105, one assessed dataset each (`data/calphad/dataset_selection.csv`, 1 to 16 candidates per pair) |
| Phases | liquid, FCC, BCC, HCP, ordered B2, σ, Laves (C14/C15/C36), μ and the binary compounds of each pair |
| File | `data/calphad/hea_core.tdb`, rebuilt by `python scripts/build_calphad_db.py` |

**Dataset choice per pair.** A dataset is eligible if it loads in pycalphad, has a single-species liquid, is second-generation, and is not marked "incomplete" or "old". Among eligible datasets the order of preference is:

1. the standard sublattice models for σ (10:4:16), Laves (2:1) and μ (1:4:2:6), so these phases can mix across pairs;
2. the most recent assessment;
3. the Landolt-Börnstein selection.

Only three of the chosen datasets use a non-standard model (Cr-Mn, Fe-Mo, Mn-V).

**Merging.** Three problems had to be fixed before the merged database reproduced the original binaries:

1. **Vacancies.** Some datasets allow vacancies on the metal sublattice. In a shared phase this creates unphysically low energies, so vacancies were removed from the metal sublattices of shared phases.
2. **Duplicate terms.** Each dataset carries its own value for pure-element terms of σ, Laves and μ. pycalphad adds duplicates together, so exactly one value is kept per term: the most common one, with ties broken by the most recent dataset. The datasets disagreed on 28 such terms. Another 6 conflicts concern vacancy terms of B2, which are unused because vacancies are not allowed on the B2 metal sublattices. All 34 are listed in `merge_conflicts.csv`.
3. **Ordered phases.** These are modelled in several incompatible ways. B2 was rebuilt as one shared phase from the 18 datasets that model it the same way (0.5:0.5 on top of BCC). Ordered FCC phases (L1₂) are not included.

**Check against the source files.** Equilibria in the merged database match the original datasets for the binaries tested:

| System | Result |
|---|---|
| Co-Cr, Mo-W | FCC, BCC |
| Cr-Fe | σ |
| Fe-Nb, Cr-Nb | Laves |
| Co-Mo | μ + Co₃Mo |
| Al-Ni, Al-Fe, Co-Ti | B2 |

## Validation

**Well-known alloys** (`data/calphad/benchmark_alloys.csv`): all six are predicted correctly at 1000 °C.

| Alloy | Reported | CALPHAD 1000 °C | CALPHAD 700 °C |
|---|---|---|---|
| CoCrFeMnNi | FCC; Cr-rich BCC/σ only after long ageing | FCC | FCC + 1.5 % BCC |
| CoCrFeNi | FCC | FCC | FCC |
| AlCoCrFeNi | BCC + B2 | B2 | B2 + BCC |
| Al0.3CoCrFeNi | FCC | FCC | FCC + 8 % BCC |
| NbMoTaW | BCC | BCC | BCC |
| HfNbTaTiZr | BCC; BCC + HCP after ageing | BCC | BCC + 10 % HCP |

**Against reported microstructures in the dataset** (`validation_vs_measured.csv`): 1,656 phase records were compared with the calculated phase class at 1000 °C.

| Records | n | Agreement | Balanced accuracy | Always guessing the commonest class |
|---|---|---|---|---|
| All | 1656 | 75.6 % | 0.62 | 48.7 % |
| Annealed / homogenised / wrought | 379 | 70.7 % | 0.55 | 34.8 % |
| As-cast | 694 | 70.3 % | 0.62 | 39.9 % |

How each class fares:

- Single-phase BCC is recovered 89 % of the time, and single-phase FCC 88 %.
- Two-phase FCC+BCC alloys are mostly predicted to contain an intermetallic: only 9 of 116 are recovered.
- 38 % of reported intermetallic-containing alloys are predicted as solid solutions.

On its own the calculation is weaker than the ML phase classifier (balanced accuracy ≈ 0.81), so it is used as an extra input and a physical cross-check, not as a replacement.

## Use in the models (experiment 9, `ab_test_summary.csv`)

The test added seven summary inputs:

- FCC fraction at 1000 °C
- BCC + B2 fraction at 1000 °C
- B2 fraction at 1000 °C
- intermetallic fraction at 1000 °C and at 700 °C
- melting start
- a coverage flag

Composition-grouped 5-fold CV was repeated three times with the inputs and without them. They were kept only where error fell in all three repeats:

| Property | Without | With | Repeats better | Used |
|---|---|---|---|---|
| Tensile yield strength (MAE, MPa) | 159.5 | 157.4 | 3/3 | yes |
| Tensile elongation (MAE, %) | 13.24 | 12.58 | 3/3 | yes |
| Hardness (MAE, HV) | 59.1 | 58.7 | 2/3 | no |
| UTS (MAE, MPa) | 168.8 | 167.9 | 2/3 | no |
| Compressive yield strength (MAE, MPa) | 172.7 | 172.4 | 1/3 | no |
| Phase (balanced accuracy) | 0.808 | 0.806 | 1/3 | no |

Adding all 22 CALPHAD columns instead of the seven summary inputs was never better.

## In the app

- **Pre-computed results.** `data/processed/calphad_features.csv` holds results for all 1,817 dataset alloys made only of the 15 elements, at 700 and 1000 °C, plus melting start and end in 200 °C steps.
- **Live results.** With `pip install -r requirements-calphad.txt`, the predictor calculates new alloys live (about 3–6 s each). The predictor page shows the phases, and the two CALPHAD-using models take the values as inputs.
- **Fallback.** Without pycalphad, or during inverse design (thousands of candidates), new alloys have no CALPHAD values. Those rows use each model's fallback version, trained the same way without CALPHAD inputs and with its own uncertainty calibration.

## Limitations

- **Binary extrapolation only.** There are no ternary parameters. A commercial HEA database such as Thermo-Calc TCHEA includes key ternaries and will be more accurate.
- **No ordered FCC.** L1₂ (γ′) is not modelled. Ni-rich Al/Ti alloys will miss γ′.
- **Assumed endmembers.** Unassessed sigma, Laves and mu endmembers default to zero Gibbs energy, the usual CALPHAD convention, so these phases do not take up elements that their binaries never included.
- **Magnetism in B2.** pycalphad 0.12 warns that the magnetic contribution of a partitioned (order-disorder) phase is
  not substituted exactly. Fe-, Co- or Ni-rich B2 energies are therefore slightly approximate. The same calculation is
  used for training and prediction, so the model inputs are consistent.
- **Equilibrium only.** Cast alloys are often not at equilibrium.
- **Coarse melting values.** The solidus estimate is the first liquid in 200 °C steps, so the true solidus can be up to 200 °C lower.
