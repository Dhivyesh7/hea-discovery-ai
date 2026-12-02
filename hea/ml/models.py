"""Candidate learners and their hyper-parameter search spaces.

scikit-learn learners are always available. XGBoost, LightGBM and CatBoost are added automatically when
the packages are installed (see requirements-optional.txt); the training report records which were used.
"""
from __future__ import annotations

from scipy.stats import loguniform, randint, uniform
from sklearn.ensemble import (ExtraTreesClassifier, ExtraTreesRegressor, GradientBoostingRegressor,
                              HistGradientBoostingClassifier, HistGradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def regressors(seed: int = 0, fast: bool = False) -> dict:
    n = 150 if fast else 300
    c = {
        "ridge": (make_pipeline(StandardScaler(), Ridge()), {"ridge__alpha": loguniform(1e-2, 1e3)}),
        "random_forest": (RandomForestRegressor(n_estimators=n, random_state=seed, n_jobs=-1),
                          {"max_features": uniform(0.2, 0.7), "min_samples_leaf": randint(1, 6), "max_depth": [None, 12, 20]}),
        "extra_trees": (ExtraTreesRegressor(n_estimators=n, random_state=seed, n_jobs=-1),
                        {"max_features": uniform(0.3, 0.7), "min_samples_leaf": randint(1, 5), "max_depth": [None, 15, 25]}),
        "gradient_boosting": (GradientBoostingRegressor(random_state=seed),
                              {"n_estimators": randint(150, 500), "learning_rate": loguniform(0.02, 0.15),
                               "max_depth": randint(2, 6), "subsample": uniform(0.6, 0.4), "min_samples_leaf": randint(1, 8)}),
        "hist_gradient_boosting": (HistGradientBoostingRegressor(random_state=seed),
                                   {"learning_rate": loguniform(0.02, 0.2), "max_leaf_nodes": randint(8, 48),
                                    "min_samples_leaf": randint(5, 30), "l2_regularization": loguniform(1e-4, 10.0),
                                    "max_iter": randint(150, 500)}),
    }
    try:
        from xgboost import XGBRegressor
        c["xgboost"] = (XGBRegressor(random_state=seed, n_jobs=2, tree_method="hist"),
                        {"n_estimators": randint(200, 700), "learning_rate": loguniform(0.02, 0.2), "max_depth": randint(3, 8),
                         "subsample": uniform(0.6, 0.4), "colsample_bytree": uniform(0.5, 0.5), "reg_lambda": loguniform(1e-2, 10)})
    except Exception:
        pass
    try:
        from lightgbm import LGBMRegressor
        c["lightgbm"] = (LGBMRegressor(random_state=seed, verbose=-1),
                         {"n_estimators": randint(200, 700), "learning_rate": loguniform(0.02, 0.2), "num_leaves": randint(8, 64),
                          "min_child_samples": randint(5, 30), "subsample": uniform(0.6, 0.4), "colsample_bytree": uniform(0.5, 0.5)})
    except Exception:
        pass
    try:
        from catboost import CatBoostRegressor
        c["catboost"] = (CatBoostRegressor(random_state=seed, verbose=0),
                         {"iterations": randint(300, 900), "learning_rate": loguniform(0.02, 0.2), "depth": randint(4, 8)})
    except Exception:
        pass
    return c


def classifiers(seed: int = 0, fast: bool = False) -> dict:
    n = 150 if fast else 300
    return {
        "logistic": (make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, class_weight="balanced")),
                     {"logisticregression__C": loguniform(1e-2, 1e2)}),
        "random_forest": (RandomForestClassifier(n_estimators=n, random_state=seed, n_jobs=-1, class_weight="balanced"),
                          {"max_features": uniform(0.2, 0.7), "min_samples_leaf": randint(1, 5), "max_depth": [None, 12, 20]}),
        "extra_trees": (ExtraTreesClassifier(n_estimators=n, random_state=seed, n_jobs=-1, class_weight="balanced"),
                        {"max_features": uniform(0.3, 0.7), "min_samples_leaf": randint(1, 5), "max_depth": [None, 15, 25]}),
        "hist_gradient_boosting": (HistGradientBoostingClassifier(random_state=seed, class_weight="balanced"),
                                   {"learning_rate": loguniform(0.02, 0.2), "max_leaf_nodes": randint(8, 48),
                                    "min_samples_leaf": randint(5, 30), "l2_regularization": loguniform(1e-4, 10.0),
                                    "max_iter": randint(100, 400)}),
    }
