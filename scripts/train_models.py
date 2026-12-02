"""Stage 3: train, validate and save all models, then compute global SHAP importances and the model report.

    python scripts/train_models.py                 # all targets (~1 h on 2 CPU cores)
    python scripts/train_models.py --fast --targets hardness ys_T
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hea.ml.train import train_all  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", nargs="*")
    ap.add_argument("--fast", action="store_true", help="150 trees instead of 300 for forests")
    ap.add_argument("--n-iter", type=int, default=8, help="random-search iterations per (outer fold, learner)")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    train_all(a.targets, fast=a.fast, n_iter=a.n_iter, seed=a.seed)
    from postprocess_models import main as post  # noqa: E402
    post()


if __name__ == "__main__":
    main()
