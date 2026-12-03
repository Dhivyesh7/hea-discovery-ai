import pandas as pd
import pytest

from hea.composition import normalize
from hea.descriptors import to_matrix
from hea import physics as PH
from hea.paths import RESOURCES


def test_elastic_table_corrections():
    e = pd.read_csv(RESOURCES / "elastic.csv").set_index("symbol")
    assert e.loc["Mo", "shear_modulus_GPa"] == pytest.approx(125.6, abs=0.5)   # tabulated 20 GPa was wrong
    assert 70 < e.loc["Mn", "shear_modulus_GPa"] < 95                           # filled from E and B
    assert pd.isna(e.loc["Si", "shear_modulus_GPa"])                            # implausible source data left empty


def test_strengthening_estimates_are_sensible():
    names = ["CoCrFeMnNi", "HfNbTaTiZr", "MoNbTaW", "MoNbTaVW"]
    d = PH.compute(to_matrix([normalize(n) for n in names]), 25.0)
    cantor, hfnb, monb, monbv = d.phys_ss_vec.tolist()
    assert cantor < 200 < hfnb                 # refractory BCC >> Cantor FCC lattice friction
    assert 700 < hfnb < 1100 and 700 < monb < 1300   # measured RT yield ~930 / ~1060 MPa
    assert monbv > monb                        # adding V raises strength (as measured)
    hot = PH.compute(to_matrix([normalize("HfNbTaTiZr")]), 800.0)
    assert hot.phys_ss_bcc_T.iloc[0] < d.phys_ss_bcc_T.iloc[1]     # thermal activation lowers strength
    hp = PH.compute(to_matrix([normalize("CoCrFeMnNi")]), 25.0, 4.0)
    assert hp.phys_hp.iloc[0] == pytest.approx(0.5)
