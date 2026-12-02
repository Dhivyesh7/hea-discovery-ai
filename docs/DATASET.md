# Dataset documentation

`data/processed/measurements.csv` is the single source of truth for training, the literature explorer and the evidence shown next to every prediction. It is rebuilt by `python scripts/build_dataset.py`.

## Sources used

| Key | Source | Licence | What is used |
|---|---|---|---|
| `mpea2020` | Borg et al., *Expanded dataset of mechanical properties and observed phases of multi-principal element alloys*, Sci. Data 7, 430 (2020), doi:10.1038/s41597-020-00768-9 — GitHub `CitrineInformatics/MPEA_dataset` (same data as Figshare 10.6084/m9.figshare.12642953) | Apache-2.0 | All 1,545 rows: composition, processing, microstructure, grain size, HV, YS, UTS / max. compressive strength, elongation / compressive strain, test type (T/C), test temperature, DOI, title, year. Includes the corrected Gorsse 2018 and Couzinié 2018 compilations. |
| `ultera_amk` | ULTERA community contributions by A. M. Krajewski (Phases Research Lab, Penn State) — GitHub `amkrajewski/ultera-contribute-amkrajewski` | LGPL-3.0 | Rows with `Source = EXP` only. Includes Detor et al. 2022 (GE RHEA hardness/ductility), the Wang et al. 2023 hardness compilation, and many single-paper extractions (2024–2026). DFT files are skipped. |
| `manual` | Your own lab results in `data/raw/manual/*.csv` (see `TEMPLATE.csv`) | yours | Same schema; an identifier such as `lab:2026-001` can stand in for a DOI. |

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
