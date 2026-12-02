from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("HEA_ROOT", Path(__file__).resolve().parents[1]))
RESOURCES = Path(__file__).resolve().parent / "resources"
DATA = ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
MODELS = Path(os.environ.get("HEA_MODELS", ROOT / "models"))
FRONTEND = ROOT / "frontend"
DOCS = ROOT / "docs"
