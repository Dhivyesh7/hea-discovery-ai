"""Build hea/resources/elastic.csv: shear modulus, Poisson ratio and atomic volume per element.

Source: pymatgen dev_scripts/periodic_table_resources/elemental_properties.yaml (MIT licence), which tabulates
the Wikipedia "Elastic properties of the elements" data page. That table contains known errors (e.g. Mo shear
modulus 20 GPa; the correct value is ~120-126 GPa). We therefore cross-check each tabulated shear modulus G
against two independent estimates from the same page: G_E = E / (2(1+nu)) and G_B = 3B(1-2nu) / (2(1+nu)).
If G_E and G_B agree within 30 % but the tabulated G differs from G_E by more than 30 %, G_E is used and the
correction is logged. Missing Poisson ratios are derived from (E, B) where possible.

    python scripts/build_elastic_table.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "external" / "pymatgen_elemental_properties.yaml"
N_A = 6.02214076e23


def main():
    d = yaml.safe_load(SRC.read_text())
    G, E, NU, B, V = (d[k]["data"] for k in ("Rigidity modulus", "Youngs modulus", "Poissons ratio", "Bulk modulus", "Molar volume"))
    rows, log = [], []
    for el in sorted(set(V) | set(G) | set(E)):
        g, e, nu, b = G.get(el), E.get(el), NU.get(el), B.get(el)
        if nu is None and e and b:
            nu_d = (3 * b - e) / (6 * b)
            if nu_d > 0.40:   # implausible for a solid element; the source E or B is probably wrong
                log.append(f"{el}: E/B imply Poisson ratio {nu_d:.2f} (implausible) - elastic data left empty")
                rows.append({"symbol": el, "shear_modulus_GPa": None, "poisson": None,
                             "atomic_volume_A3": None if V.get(el) is None else V[el] * 1e24 / N_A})
                continue
            nu = nu_d
            log.append(f"{el}: Poisson ratio derived from E and B = {nu:.3f}")
        g_e = e / (2 * (1 + nu)) if e and nu is not None else None
        g_b = 3 * b * (1 - 2 * nu) / (2 * (1 + nu)) if b and nu is not None else None
        if g is None and e and b:
            g_new = 3 * b * e / (9 * b - e)
            log.append(f"{el}: shear modulus missing, derived from E and B = {g_new:.1f} GPa")
            g = g_new
        elif g is not None and g_e and g_b and abs(g_e - g_b) <= 0.3 * g_e and abs(g - g_e) > 0.3 * g_e:
            log.append(f"{el}: tabulated shear modulus {g} GPa contradicts E- and B-derived values "
                       f"({g_e:.1f}, {g_b:.1f}); using {g_e:.1f} GPa")
            g = g_e
        vol = V.get(el)
        rows.append({"symbol": el, "shear_modulus_GPa": g, "poisson": nu,
                     "atomic_volume_A3": None if vol is None else vol * 1e24 / N_A})
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "hea" / "resources" / "elastic.csv", index=False)
    (ROOT / "hea" / "resources" / "elastic_corrections.txt").write_text("\n".join(log) + "\n")
    print("\n".join(log))
    print(f"wrote {len(out)} elements")


if __name__ == "__main__":
    sys.exit(main())
