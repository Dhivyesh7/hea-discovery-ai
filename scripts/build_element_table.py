"""Build the elemental property tables used by the descriptor engine.

Sources (all redistributed under their original licences, see data/external/README.md):
  * Magpie elemental property tables (Ward et al., npj Comput. Mater. 2, 16028 (2016)),
    as distributed with matminer (BSD-style licence).
  * Metallic radii assessed by Miracle et al., Int. Mater. Rev. 55, 218 (2010),
    doi:10.1179/095066010X12646898728200 (Magpie "MiracleRadius" table).
  * Binary liquid mixing enthalpies (Miedema model) tabulated by
    Takeuchi & Inoue, Mater. Trans. 46, 2817 (2005) (matminer MiedemaLiquidDeltaHf.tsv).
  * HHI production/reserve indices: Gaultois et al., Chem. Mater. 25, 2911 (2013).

Usage:
    python scripts/build_element_table.py <path-to-matminer/utils/data_files>
Writes hea/resources/elements.csv and hea/resources/mixing_enthalpy.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "hea" / "resources"

SYMBOLS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr "
    "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu "
    "Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu"
).split()

TABLES = {
    "miracle_radius_pm": "MiracleRadius",
    "atomic_radius_A": "AtomicRadius",
    "electronegativity": "Electronegativity",
    "melting_K": "MeltingT",
    "ns_valence": "NsValence",
    "np_valence": "NpValence",
    "nd_valence": "NdValence",
    "atomic_weight": "AtomicWeight",
    "density_g_L": "Density",
    "shear_modulus_GPa": "ShearModulus",
    "bulk_modulus_GPa": "BulkModulus",
    "hhi_production": "HHIp",
    "hhi_reserves": "HHIr",
    "group": "Column",
    "period": "Row",
}


def read_table(path: Path) -> list[float | None]:
    vals: list[float | None] = []
    for line in path.read_text().splitlines():
        s = line.strip()
        try:
            vals.append(float(s))
        except ValueError:
            vals.append(None)
    return vals


def main(data_files: Path) -> None:
    magpie = data_files / "magpie_elementdata"
    rows = []
    cols = {k: read_table(magpie / f"{v}.table") for k, v in TABLES.items()}
    for z, sym in enumerate(SYMBOLS, start=1):
        r = {"symbol": sym, "Z": z}
        for k, vals in cols.items():
            r[k] = vals[z - 1] if z - 1 < len(vals) else None
        rows.append(r)
    el = pd.DataFrame(rows)
    # valence electron concentration convention used in HEA literature (s + p + d, f excluded)
    el["vec"] = el[["ns_valence", "np_valence", "nd_valence"]].sum(axis=1, min_count=1)
    el["density_g_cm3"] = el["density_g_L"] / 1000.0
    el = el.drop(columns=["density_g_L"])
    OUT.mkdir(parents=True, exist_ok=True)
    el.to_csv(OUT / "elements.csv", index=False)

    mix = pd.read_csv(data_files / "MiedemaLiquidDeltaHf.tsv", sep=r"\s+")
    mix.columns = ["A", "B", "dH_kJ_mol"]
    mix.to_csv(OUT / "mixing_enthalpy.csv", index=False)
    print(f"elements: {len(el)} rows, mixing pairs: {len(mix)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
