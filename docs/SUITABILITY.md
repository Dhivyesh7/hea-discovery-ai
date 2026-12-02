# Application-suitability screening

The suitability engine (`hea/services/suitability.py`) is deliberately simple and transparent. It answers *"is this alloy worth testing for application X, and what is missing?"*, never *"is it qualified?"*.

## How a score is computed

For every application profile:

1. Each criterion compares a predicted property or a composition descriptor with a screening threshold.
2. For ML-predicted properties the probability of meeting the threshold is estimated from the calibrated 68 % interval (normal approximation, using the half-width on the relevant side). Descriptors (density, melting point, HHI) are treated as exact.
3. **Fit score** = weighted mean probability over criteria. Composition rules can lower it (e.g. Ni/Co/Cr/V/Al/Cu for biomedical use halves the score).
4. **Evidence coverage** is a fixed, documented share of the application's *decisive* requirements that mechanical predictions can address at all (e.g. 0.25 for marine, where corrosion dominates).
5. Verdict: ≥ 0.70 "Promising candidate (screening level)", ≥ 0.45 "Possible fit with caveats", otherwise "Unlikely fit"; low coverage is called out.

Every profile lists the **missing evidence** (corrosion, fatigue, creep, oxidation, biocompatibility, irradiation, hydrogen embrittlement, …) and the **tests required** before any industrial recommendation. Corrosion resistance, fatigue life, creep resistance and biocompatibility are never inferred from mechanical properties.

## Thresholds

Thresholds are screening heuristics set at property levels typical of incumbent alloy classes for each use, not design allowables. Edit `APPLICATIONS` to adapt them to a specific component.

| Application | Criteria (weight) | Coverage |
|---|---|---|
| Aerospace & structural | tensile YS ≥ 700 MPa (3), elongation ≥ 10 % (3), specific YS ≥ 110 MPa·cm³/g (2), density ≤ 8.0 g/cm³ (1) | 0.45 |
| Automotive | YS ≥ 500 (2), elongation ≥ 20 % (3), UTS ≥ 800 (1), density ≤ 8.0 (1), HHI ≤ 3000 (1) | 0.45 |
| High temperature | mean T_m ≥ 2000 K (2), compressive YS at 800 °C ≥ 500 MPa (2), at 1000 °C ≥ 300 MPa (3), density ≤ 10 (1) | 0.40 |
| Wear resistant | hardness ≥ 500 HV (4), elongation ≥ 2 % (1) | 0.55 |
| Energy & power | YS ≥ 400 (2), elongation ≥ 15 % (2), mean T_m ≥ 1700 K (1); Co flagged for nuclear activation | 0.35 |
| Marine | YS ≥ 350 (2), elongation ≥ 20 % (2); Cr presence noted but corrosion must be measured | 0.25 |
| Cryogenic | P(FCC) ≥ 0.6 (3), RT elongation ≥ 30 % (2), YS ≥ 300 (1) | 0.35 |
| Biomedical | share of Ti/Zr/Nb/Ta/Mo/Hf/Sn ≥ 80 % (3), YS ≥ 400 (1), elongation ≥ 10 % (1); Ni/Co/Cr/V/Al/Cu flagged | 0.20 |

## Example interpretation

An alloy with predicted 650 HV and 2 % elongation scores well for wear resistance, poorly for automotive or aerospace parts that must deform, and the risk list states: *"High hardness with low predicted ductility: suitable for wear surfaces but not for parts that must deform."*
