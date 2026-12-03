# Dataset documentation

`data/processed/measurements.csv` is the single source of truth for training, the literature explorer and the evidence shown next to every prediction. It is rebuilt by `python scripts/build_dataset.py`.

## Sources used

| Key | Source | Licence | What is used |
|---|---|---|---|
| `mpea2020` | Borg et al., *Expanded dataset of mechanical properties and observed phases of multi-principal element alloys*, Sci. Data 7, 430 (2020), doi:10.1038/s41597-020-00768-9 — GitHub `CitrineInformatics/MPEA_dataset` (same data as Figshare 10.6084/m9.figshare.12642953) | Apache-2.0 | All 1,545 rows: composition, processing, microstructure, grain size, HV, YS, UTS / max. compressive strength, elongation / compressive strain, test type (T/C), test temperature, DOI, title, year. Includes the corrected Gorsse 2018 and Couzinié 2018 compilations. |
| `ultera_amk` | ULTERA community contributions by A. M. Krajewski (Phases Research Lab, Penn State) — GitHub `amkrajewski/ultera-contribute-amkrajewski` | LGPL-3.0 | Rows with `Source = EXP` only. Includes Detor et al. 2022 (GE RHEA hardness/ductility), the Wang et al. 2023 hardness compilation, and many single-paper extractions (2024–2026). DFT files are skipped. |
| `zenodo_23199438` | Debnath, Mishra & Mathew (2026), *Dataset for "Data-Driven Discovery, Processing Optimization, and Experimental Validation of Novel High-Entropy Alloys"*, doi:10.5281/zenodo.23199438 | CC BY 4.0 | Tensile YS and elongation with homogenisation temperature/time, cold-rolling reduction and annealing temperature/time, one DOI per row. Zenodo is not reachable from the automated build, so download `training_dataset_aggregated.csv` into `data/raw/zenodo_23199438/` and rerun `scripts/build_dataset.py --no-fetch`. 321 of 652 rows carry no DOI and are skipped; 293 K in the heat-treatment columns means "step not performed"; elongation 0 means "not reported". 108 tests that duplicate MPEA/ULTERA rows are kept once (the Zenodo copy, which carries the numeric processing parameters). |
| `manual` | Your own lab results in `data/raw/manual/*.csv` (see `TEMPLATE.csv`) | yours | Same schema; an identifier such as `lab:2026-001` can stand in for a DOI. |

**External validation only:** the Iowa State dataset (doi:10.5281/zenodo.7675806) lists alloys with hardness and yield strength compiled from three reviews (Senkov 2018, Couzinié 2018, Gorsse 2018). It has no per-row references or processing, ~85 % of its alloys are already in the Borg 2020 data, and its yield strengths do not state tension vs compression. It is therefore not used for training; `scripts/external_check.py` uses its hardness values for alloys absent from our data as an independent benchmark.

Sources evaluated but not ingested (with reasons) are listed in `data/processed/evaluated_sources.json` and on the *Dataset & sources* page: COD'HEM, the full ULTERA database, the Iowa State Zenodo dataset, Mendeley HEA_database, the fracture-toughness dataset, X-Yield (computed, excluded by design), Materials Project and the NIST repository.

## Record schema (`measurements.csv`)

| Column | Meaning |
|---|---|
| `record_id` | Stable row id after cleaning |
| `source`, `source_file`, `source_row` | Provenance back to the exact source row |
| `formula_raw` | Composition exactly as written in the source |
| `composition_json` | Atomic fractions (sum = 1) |
| `comp_key` | Canonical key (fractions rounded to 0.5 at.%) used for duplicate detection and grouped CV |
| `system` | Element set, e.g. `Al-Co-Cr-Fe-Ni` |
| `property` | `hardness` (HV), `ys`, `uts`, `max_strength` (MPa), `elongation`, `comp_strain` (%), `phase` |
| `test_mode` | `T` tension, `C` compression, blank for hardness/phase. **Tension and compression are never mixed.** |
| `test_temp_C`, `temp_assumed` | Test temperature; `temp_assumed = True` where the source gave none and room temperature was assumed |
| `value`, `unit` | Harmonised value. ULTERA hardness in Pa → HV with 1 HV = 9.80665 MPa; stresses Pa → MPa |
| `processing_raw`, `processing_class` | Original route code and the harmonised class CAST / ANNEAL / WROUGHT / POWDER / OTHER |
| `microstructure_raw`, `phase_class` | Original phase label and FCC / BCC / FCC+BCC / IM-containing (or empty if ambiguous) |
| `doi`, `title`, `year` | Original publication. Titles come from the MPEA dataset (Crossref-resolved); ULTERA-only DOIs have no title rather than a guessed one |

## Processing-history representation (v2)

Microstructure, and therefore properties, is set by the processing history. Every record is encoded as:

| Feature | Meaning |
|---|---|
| `p_melt`, `p_powder`, `p_am`, `p_other` | production route: melting & casting (arc/induction), powder metallurgy (milling, SPS, CIP, sintering), additive manufacturing (LPBF/SLM, DED, LENS), other/unrecognised code |
| `p_homogenized`, `p_hot_worked`, `p_cold_worked`, `p_deformed` | homogenisation; hot rolling/forging/extrusion; cold rolling/HPT/ECAP; any deformation (incl. coarse "WROUGHT") |
| `p_annealed`, `p_aged`, `p_hip` | annealing/recrystallisation; ageing (precipitation treatment); hot isostatic pressing |
| `p_quenched`, `p_slow_cooled` | water/oil quench; furnace cooling |
| `p_detail_known` | 1 if a step-by-step route code was reported, 0 if only a coarse class was |
| `p_grain_log10_um` (+`p_grain_known`) | grain size |
| `p_cold_reduction_pct`, `p_anneal_T_C`, `p_anneal_t_log10_h`, `p_hom_T_C` (+ `*_known`) | numeric processing parameters where the source reports them |

Unknown numbers are stored as −1 together with a `*_known` = 0 flag, so the models can tell "not reported" apart from zero. ULTERA route codes (e.g. `AAM+H+WQ+CR+A+WQ` = arc melted, homogenised, water quenched, cold rolled, annealed, water quenched) are parsed token by token in `hea/data/processing.py`. Unrecognised codes (e.g. `SD`) map to `p_other` rather than being guessed. The coarse five-class label is kept as well.

Rationale from the literature: grain size and test temperature strongly change the tensile properties of CoCrFeMnNi (Otto et al., Acta Mater. 61, 5743 (2013), doi:10.1016/j.actamat.2013.06.018). Cold rolling followed by annealing at different temperatures moves alloys between partial recrystallisation, full recrystallisation and grain growth, with large strength changes (e.g. Al0.3CoCrFeNi, PMC8840145). Ageing and HIP add precipitation strengthening (doi:10.20517/microstructures.2023.65).

## Cleaning steps (in order)

1. Parse every formula (handles `Al0.5CoCrFeNi`, `Ti30 Zr30 Hf16 Nb24`, `(FeCoNi)86Al7Ti7`, LaTeX subscripts). Unparsable formulas are logged.
2. Keep alloys with ≥ 3 elements above 0.1 at.% and elements that have complete descriptor data.
3. Drop rows without a DOI.
4. Harmonise processing and phase labels.
5. Reject physically implausible values (ranges in `hea/data/build.py::RANGES`), logged with source and DOI.
6. Remove duplicates: same property, test mode, alloy, DOI, temperature (±5 °C) and processing class with values within 2 %. The curated MPEA row is kept in preference to the ULTERA copy.
7. Fill missing titles for ULTERA rows whose DOI also appears in the MPEA references.

`data/processed/cleaning_log.json` records the row count after each step, the rejected values and unparsable formulas.

## Training subsets

| Target | Filter |
|---|---|
| Hardness | `property = hardness`, 10–50 °C |
| Yield strength (tension) | `ys`, `T`, 10–50 °C |
| UTS | `uts`, `T`, 10–50 °C |
| Elongation | `elongation`, `T`, 10–50 °C |
| Yield strength (compression) | `ys`, `C`, all temperatures (temperature is a model input) |
| Phase | `phase` rows with a non-empty `phase_class` |

## Known limitations of the data

* Processing is captured only as five classes; grain size, thermomechanical schedule, specimen geometry and strain rate are not model inputs. This is the main reason tensile properties are hard to predict.
* Nominal compositions are used; measured (EDS/ICP) compositions and interstitial contents (O, N, C) are rarely reported.
* Literature data are biased towards a few systems (Cantor-type 3d alloys, Al–Co–Cr–Fe–Ni and refractory Hf–Nb–Ta–Ti–Zr/Mo–Nb–Ta–W). Predictions outside these regions are flagged by the applicability-domain check.
* Values digitised from figures by the source curators carry digitisation error.
