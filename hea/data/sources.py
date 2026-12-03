"""Registry of data sources and the collector that fetches them.

Only openly licensed sources that carry a DOI for every measurement are ingested.
Sources that were evaluated but could not be ingested are listed in docs/DATASET.md with the reason.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..paths import RAW


@dataclass
class Source:
    key: str
    name: str
    citation: str
    doi: str
    licence: str
    git_url: str
    files: list[str] = field(default_factory=list)
    notes: str = ""


SOURCES: dict[str, Source] = {
    "mpea2020": Source(
        key="mpea2020",
        name="Expanded MPEA mechanical-property dataset (Citrine Informatics / UCSB / AFRL)",
        citation=("C.K.H. Borg, C. Frey, J. Moh, T.M. Pollock, S. Gorsse, D.B. Miracle, O.N. Senkov, "
                  "B. Meredig, J.E. Saal, Expanded dataset of mechanical properties and observed phases of "
                  "multi-principal element alloys, Scientific Data 7, 430 (2020)"),
        doi="10.1038/s41597-020-00768-9",
        licence="Apache-2.0 (repository); data also on Figshare 10.6084/m9.figshare.12642953",
        git_url="https://github.com/CitrineInformatics/MPEA_dataset.git",
        files=["MPEA_dataset.csv", "references/references.csv"],
        notes=("Includes and corrects the Gorsse et al. 2018 (10.1016/j.dib.2018.11.111) and Couzinie et al. 2018 "
               "(10.1016/j.dib.2018.10.071) compilations, plus 2019 literature. 1545 records, 630 alloys, 265 DOIs."),
    ),
    "ultera_amk": Source(
        key="ultera_amk",
        name="ULTERA database community contributions (A.M. Krajewski, Phases Research Lab, Penn State)",
        citation=("A.M. Krajewski et al., ULTERA database of high entropy alloys (ARPA-E ULTIMATE); "
                  "contribution repository github.com/amkrajewski/ultera-contribute-amkrajewski"),
        doi="",
        licence="LGPL-3.0 (repository)",
        git_url="https://github.com/amkrajewski/ultera-contribute-amkrajewski.git",
        files=["*.csv"],
        notes=("Long-format records, one DOI per row; only rows tagged Source=EXP are used. Includes Detor et al. 2022 "
               "(10.1016/j.dib.2022.108582), the Wang et al. 2023 hardness compilation (10.1016/j.ijrmhm.2023.106246) "
               "and many single-paper extractions. DFT rows (e.g. Jang2024_DFT_RCCA) are excluded."),
    ),
    "zenodo_23199438": Source(
        key="zenodo_23199438",
        name="HEA tensile dataset with processing parameters (Debnath, Mishra & Mathew 2026)",
        citation=('Dataset for "Data-Driven Discovery, Processing Optimization, and Experimental Validation of Novel '
                  'High-Entropy Alloys", Zenodo (2026)'),
        doi="10.5281/zenodo.23199438",
        licence="CC BY 4.0",
        git_url="",
        files=["training_dataset_aggregated.csv"],
        notes=("Manual download into data/raw/zenodo_23199438/. Tensile YS and elongation with homogenisation, cold-rolling "
               "and annealing parameters; rows without a DOI are skipped."),
    ),
}

ELEMENT_DATA_CITATIONS = [
    "L. Ward, A. Agrawal, A. Choudhary, C. Wolverton, npj Comput. Mater. 2, 16028 (2016) - Magpie elemental tables (via matminer)",
    "D.B. Miracle et al., Int. Mater. Rev. 55, 218 (2010), doi:10.1179/095066010X12646898728200 - metallic radii",
    "A. Takeuchi, A. Inoue, Mater. Trans. 46, 2817 (2005) - binary mixing enthalpies (Miedema model)",
    "M.W. Gaultois et al., Chem. Mater. 25, 2911 (2013) - HHI supply-concentration indices",
]


def collect(dest: Path = RAW, keys: list[str] | None = None) -> dict:
    """Shallow-clone each source repository into data/raw/<key> and write a provenance manifest."""
    dest.mkdir(parents=True, exist_ok=True)
    manifest = {"collected_at": datetime.now(timezone.utc).isoformat(), "sources": {}}
    for key, src in SOURCES.items():
        if keys and key not in keys:
            continue
        target = dest / key
        if not src.git_url:  # manual-download source
            manifest["sources"][key] = {**asdict(src), "commit": None, "path": str(target), "present": target.exists()}
            continue
        if not target.exists():
            subprocess.run(["git", "clone", "--depth", "1", src.git_url, str(target)], check=True)
        commit = subprocess.run(["git", "-C", str(target), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        manifest["sources"][key] = {**asdict(src), "commit": commit, "path": str(target)}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
