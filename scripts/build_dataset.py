"""Stage 1+2: collect sources (git) and build data/processed/measurements.csv.

    python scripts/build_dataset.py            # clone sources if missing, then clean/merge
    python scripts/build_dataset.py --no-fetch # rebuild from existing data/raw
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hea.data.build import build  # noqa: E402
from hea.data.sources import collect  # noqa: E402
from hea.paths import PROCESSED  # noqa: E402

EVALUATED = [
    {"name": "COD'HEM - Consolidated Database of High Entropy Materials (Clemson University)",
     "reference": "M. Singh, E. Barr, D. Aidhy, Comput. Mater. Sci. 248, 113588 (2025)",
     "status": "not ingested",
     "reason": "Web database; not reachable from the build environment's network allow-list, so no bulk export could be "
               "verified. It builds on the Gorsse 2018 / Couzinie 2018 compilations already included via Borg 2020. "
               "Add an export to data/raw/manual/ and extend hea/data/build.py to ingest it."},
    {"name": "ULTERA main database (Penn State, ARPA-E ULTIMATE)",
     "reference": "Zenodo backups are access-restricted",
     "status": "partially ingested",
     "reason": "The full database requires API access. The openly licensed community-contribution repository "
               "(amkrajewski/ultera-contribute-amkrajewski, LGPL-3.0) was ingested instead; only EXP rows are used."},
    {"name": "Citrine Informatics / Figshare copy of the MPEA dataset",
     "reference": "doi:10.6084/m9.figshare.12642953",
     "status": "ingested (GitHub mirror)",
     "reason": "Same dataset as the CitrineInformatics/MPEA_dataset GitHub repository, which was used directly."},
    {"name": "Iowa State dataset for ML prediction of yield strength and hardness of MPEAs",
     "reference": "doi:10.5281/zenodo.7675806 (2023)",
     "status": "external validation only",
     "reason": "No per-row references or processing; ~85 % of alloys already in Borg 2020; yield strengths mix tension and "
               "compression. Its hardness values for unseen alloys are used as an independent benchmark (scripts/external_check.py)."},
    {"name": "SGTE collection of binary CALPHAD datasets (Hallstedt, Calphad 2025)", "reference": "doi:10.1016/j.calphad.2025.102833",
     "status": "used for CALPHAD phase calculations (not property data)",
     "reason": "2,773 open thermodynamic binary datasets; one per pair merged into data/calphad/hea_core.tdb for 15 elements; "
               "equilibrium phase fractions feed the tensile yield-strength and elongation models (docs/CALPHAD.md)."},
    {"name": "LLM-generated HEA database (Chizhevskiy et al., Sci. Data 2026)", "reference": "doi:10.1038/s41597-026-06930-z; data doi:10.17632/j75v9bbbjz",
     "status": "evaluated, not used for training",
     "reason": "Phase labels extracted by a language model; authors report 78.3 % phase accuracy and it agrees with our curated "
               "labels 74.7 % of the time (curated sources agree 89.8 %). Too noisy for training."},
    {"name": "1,200-instance HEA phase spreadsheet (user supplied)", "reference": "DOI per row",
     "status": "evaluated, not used for training",
     "reason": "120 internally inconsistent rows, 161 without DOI; 84.3 % agreement with curated labels; adding the 261 usable "
               "rows did not improve the phase classifier (grouped CV)."},
    {"name": "Molecular-dynamics FeNiCrCoCu dataset (Gao et al., Phys. Scr. 2025)", "reference": "doi:10.1088/1402-4896/adbd08",
     "status": "excluded by design", "reason": "Simulated, not measured, properties."},
    {"name": "Fracture and impact toughness dataset of HEAs", "reference": "Sci. Data 10, 37 (2023), doi:10.1038/s41597-022-01911-4",
     "status": "out of scope", "reason": "Toughness is not a modelled target in this release."},
    {"name": "X-Yield multi-fidelity RHEA yield-strength dataset (LLNL)", "reference": "doi:10.6075/J0B858B0",
     "status": "excluded by design", "reason": "Values are computed with the Maresca-Curtin model, not measured."},
    {"name": "Materials Project", "reference": "materialsproject.org",
     "status": "not used", "reason": "DFT data for ordered compounds; no experimental HEA mechanical measurements."},
    {"name": "NIST Materials Data Repository", "reference": "materialsdata.nist.gov",
     "status": "not ingested", "reason": "Not reachable from the build environment; no HEA mechanical-property dataset identified."},
    {"name": "Jang 2024 DFT RCCA elastic data (in ULTERA contributions)", "reference": "ULTERA repository file Jang2024_DFT_RCCA.csv",
     "status": "excluded by design", "reason": "DFT-computed values; the project trains only on experimental measurements."},
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args()
    if not a.no_fetch:
        collect()
    df = build()
    (PROCESSED / "evaluated_sources.json").write_text(json.dumps(EVALUATED, indent=2))
    print(json.dumps(json.loads((PROCESSED / "cleaning_log.json").read_text())["final"], indent=2))
    print(f"wrote {len(df)} records to {PROCESSED / 'measurements.csv'}")


if __name__ == "__main__":
    main()
