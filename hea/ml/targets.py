"""Definitions of the prediction targets."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TargetSpec:
    key: str
    label: str
    unit: str
    prop: str                 # property name in measurements.csv
    test_mode: str            # "", "T", "C"
    temp_feature: bool        # whether test temperature is a model input
    rt_only: bool             # restrict to room temperature (<= 50 C)
    transform: str = "none"   # "none" | "log1p"
    abs_tolerance: float = 0.0
    rel_tolerances: tuple = (0.10, 0.20)
    description: str = ""
    kind: str = "regression"
    classes: tuple = field(default_factory=tuple)


TARGETS: dict[str, TargetSpec] = {
    "hardness": TargetSpec("hardness", "Vickers hardness", "HV", "hardness", "", False, True,
                           abs_tolerance=50.0,
                           description="Room-temperature Vickers hardness of bulk samples."),
    "ys_T": TargetSpec("ys_T", "Yield strength (tension)", "MPa", "ys", "T", False, True,
                       abs_tolerance=100.0,
                       description="0.2% offset yield strength from room-temperature tensile tests."),
    "uts_T": TargetSpec("uts_T", "Ultimate tensile strength", "MPa", "uts", "T", False, True,
                        abs_tolerance=100.0,
                        description="Ultimate tensile strength from room-temperature tensile tests."),
    "elongation_T": TargetSpec("elongation_T", "Tensile elongation", "%", "elongation", "T", False, True,
                               transform="log1p", abs_tolerance=5.0,
                               description="Elongation to fracture in room-temperature tensile tests."),
    "ys_C": TargetSpec("ys_C", "Yield strength (compression)", "MPa", "ys", "C", True, False,
                       abs_tolerance=150.0,
                       description="Compressive yield strength; test temperature is a model input (−196 to 1600 °C in data)."),
    "phase": TargetSpec("phase", "Phase class", "", "phase", "", False, False, kind="classification",
                        classes=("FCC", "BCC", "FCC+BCC", "IM-containing"),
                        description="Reported microstructure collapsed to FCC / BCC / FCC+BCC / intermetallic-containing."),
}

REGRESSION_TARGETS = [k for k, t in TARGETS.items() if t.kind == "regression"]
