from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import RandomizedSearchCV, TimeSeriesSplit

from app.ml.dataset import (
    FEATURE_COLUMNS,
    TARGET_COLUMN,
    build_training_dataframe,
    load_and_clean_csv,
    resolve_dataset_path,
)


def time_based_split(
    featured_df: pd.DataFrame,
    train_ratio: float = 0.8,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split DataFrame chronologically by date so validation only contains future dates."""
    unique_dates = sorted(featured_df["date"].unique())
    split_idx = max(1, int(len(unique_dates) * train_ratio))
    split_idx = min(split_idx, len(unique_dates) - 1)
    cutoff_date = unique_dates[split_idx]

    train_df = featured_df[featured_df["date"] < cutoff_date].sort_values("date").reset_index(drop=True)
    val_df = featured_df[featured_df["date"] >= cutoff_date].sort_values("date").reset_index(drop=True)
    return train_df, val_df


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_pred_clipped = np.maximum(0.0, y_pred)
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred_clipped)), 3),
        "rmse": round(float(root_mean_squared_error(y_true, y_pred_clipped)), 3),
        "r2": round(float(r2_score(y_true, y_pred_clipped)), 4),
    }


def train_and_evaluate(
    csv_path: Path | str | None = None,
    model_path: Path | str | None = None,
    metrics_path: Path | str | None = None,
    random_state: int = 42,
) -> dict:
    """Train 4 models on a chronological 80/20 split, tune HGBR, and save best artifact + metrics."""
    root = Path(__file__).resolve().parents[2]
    src = Path(csv_path) if csv_path else resolve_dataset_path(root)
    out_model = Path(model_path) if model_path else root / "instance" / "stock_model.joblib"
    out_metrics = Path(metrics_path) if metrics_path else root / "instance" / "metrics.json"

    out_model.parent.mkdir(parents=True, exist_ok=True)
    out_metrics.parent.mkdir(parents=True, exist_ok=True)

    cleaned = load_and_clean_csv(src)
    featured = build_training_dataframe(cleaned)
    train_df, val_df = time_based_split(featured, train_ratio=0.8)

    X_train = train_df[FEATURE_COLUMNS]
    y_train = train_df[TARGET_COLUMN].to_numpy()
    X_val = val_df[FEATURE_COLUMNS]
    y_val = val_df[TARGET_COLUMN].to_numpy()

    results = []

    # 1. Baseline: 7-day moving average * 7
    baseline_pred = X_val["rolling_mean_7"].to_numpy() * 7.0
    results.append({"model": "Baseline (7-day avg x 7)", "stage": "baseline", **evaluate_predictions(y_val, baseline_pred)})

    # 2. Linear Regression
    lr = LinearRegression()
    lr.fit(X_train, y_train)
    lr_metrics = evaluate_predictions(y_val, lr.predict(X_val))
    results.append({"model": "Linear Regression", "stage": "default", **lr_metrics})

    # 3. Random Forest Regressor
    rf = RandomForestRegressor(n_estimators=120, max_depth=12, random_state=random_state, n_jobs=-1)
    rf.fit(X_train, y_train)
    rf_metrics = evaluate_predictions(y_val, rf.predict(X_val))
    results.append({"model": "Random Forest Regressor", "stage": "default", **rf_metrics})

    # 4. HistGradientBoostingRegressor (before tuning)
    hgbr_default = HistGradientBoostingRegressor(random_state=random_state)
    hgbr_default.fit(X_train, y_train)
    hgbr_default_metrics = evaluate_predictions(y_val, hgbr_default.predict(X_val))
    results.append({"model": "HistGradientBoosting (default)", "stage": "before_tuning", **hgbr_default_metrics})

    # 5. Tune HistGradientBoostingRegressor with TimeSeriesSplit
    n_splits = 3 if len(X_train) >= 120 else 2
    tscv = TimeSeriesSplit(n_splits=n_splits)
    param_distributions = {
        "learning_rate": [0.02, 0.05, 0.08, 0.1, 0.15],
        "max_iter": [100, 150, 200, 300],
        "max_leaf_nodes": [15, 31, 63],
        "min_samples_leaf": [10, 20, 30, 50],
        "l2_regularization": [0.0, 0.1, 1.0, 5.0],
        "max_depth": [None, 5, 8, 12],
    }
    search = RandomizedSearchCV(
        estimator=HistGradientBoostingRegressor(random_state=random_state),
        param_distributions=param_distributions,
        n_iter=12,
        scoring="neg_mean_absolute_error",
        cv=tscv,
        random_state=random_state,
        n_jobs=-1,
    )
    search.fit(X_train, y_train)
    hgbr_tuned = search.best_estimator_
    hgbr_tuned_metrics = evaluate_predictions(y_val, hgbr_tuned.predict(X_val))
    results.append({"model": "HistGradientBoosting (tuned)", "stage": "after_tuning", **hgbr_tuned_metrics})

    candidates = [
        ("Linear Regression", lr, lr_metrics),
        ("Random Forest Regressor", rf, rf_metrics),
        ("HistGradientBoosting (default)", hgbr_default, hgbr_default_metrics),
        ("HistGradientBoosting (tuned)", hgbr_tuned, hgbr_tuned_metrics),
    ]
    best_name, best_model, best_metrics = min(candidates, key=lambda item: item[2]["mae"])

    joblib.dump(
        {
            "model": best_model,
            "model_name": best_name,
            "feature_columns": FEATURE_COLUMNS,
            "trained_at": datetime.now(timezone.utc).isoformat(),
        },
        out_model,
    )

    payload = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset": str(src.name),
        "train_rows": int(len(X_train)),
        "val_rows": int(len(X_val)),
        "train_date_range": [str(train_df["date"].min().date()), str(train_df["date"].max().date())],
        "val_date_range": [str(val_df["date"].min().date()), str(val_df["date"].max().date())],
        "best_model": best_name,
        "best_metrics": best_metrics,
        "best_params": search.best_params_,
        "models": results,
    }

    with open(out_metrics, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    return payload
