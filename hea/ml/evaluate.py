"""Regression / classification metrics including engineering-tolerance hit rates."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score, log_loss,
                             mean_absolute_error, mean_squared_error, r2_score)


def regression_metrics(y, p, abs_tol: float = 0.0, rel_tols=(0.10, 0.20)) -> dict:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    err = p - y
    rel = np.abs(err) / np.maximum(np.abs(y), 1e-9)
    out = {
        "n": int(len(y)),
        "mae": float(mean_absolute_error(y, p)),
        "rmse": float(np.sqrt(mean_squared_error(y, p))),
        "r2": float(r2_score(y, p)),
        "median_abs_error": float(np.median(np.abs(err))),
        "median_rel_error": float(np.median(rel)),
        "bias": float(np.mean(err)),
    }
    for t in rel_tols:
        out[f"within_{int(t * 100)}pct"] = float(np.mean(rel <= t))
    if abs_tol:
        out["abs_tolerance"] = float(abs_tol)
        out["within_abs_tol"] = float(np.mean(np.abs(err) <= abs_tol))
    return out


def classification_metrics(y, proba, classes) -> dict:
    classes = list(classes)
    y = np.asarray(y)
    pred = np.asarray(classes)[np.argmax(proba, axis=1)]
    cm = confusion_matrix(y, pred, labels=classes)
    recall = {c: float(cm[i, i] / cm[i].sum()) if cm[i].sum() else None for i, c in enumerate(classes)}
    return {
        "n": int(len(y)),
        "accuracy": float(accuracy_score(y, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
        "macro_f1": float(f1_score(y, pred, average="macro")),
        "log_loss": float(log_loss(y, np.clip(proba, 1e-6, 1), labels=classes)),
        "confusion_matrix": cm.tolist(),
        "labels": classes,
        "recall_by_class": recall,
        "class_counts": {c: int((y == c).sum()) for c in classes},
    }
