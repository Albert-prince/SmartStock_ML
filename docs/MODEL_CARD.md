# SmartStock ML — Model Card

## Model Overview
- **Task:** Supervised Regression — predict total units sold over the next 7 days (`target_next_7_days`).
- **Selected Model:** `HistGradientBoostingRegressor` (tuned) saved at `instance/stock_model.joblib`.
- **Training Script:** `app/ml/train.py` (`flask --app run train-stock-model`).

## Input Features (11 Past-Only Features)
All features are computed by `compute_features_for_date()` in `app/ml/dataset.py` using only dates strictly before the target date:
- **Lags:** `lag_1`, `lag_7`, `lag_14`
- **Rolling averages & volatility:** `rolling_mean_7`, `rolling_mean_14`, `rolling_mean_30`, `rolling_std_7`
- **Calendar:** `day_of_week`, `is_weekend`, `month`, `day_of_month`

## Validation Strategy & Results
- **Split:** Chronological 80/20 split (no random shuffling).
  - Train: `14,320` rows (`2013-01-31` to `2017-01-01`)
  - Validation: `3,580` rows (`2017-01-02` to `2017-12-25`)
- **Tuning:** `RandomizedSearchCV` (`n_iter=12`, `TimeSeriesSplit(n_splits=3)`, scoring `neg_mean_absolute_error`).
- **Best Hyperparameters:** `learning_rate=0.05`, `max_iter=300`, `max_depth=5`, `max_leaf_nodes=15`, `min_samples_leaf=30`, `l2_regularization=0.1`.

| Model | Stage | MAE | RMSE | R² |
|---|---|---:|---:|---:|
| Baseline (7-day avg × 7) | `baseline` | 24.098 | 32.668 | 0.9596 |
| Linear Regression | `default` | 22.736 | 30.452 | 0.9649 |
| Random Forest Regressor | `default` | 20.579 | 27.528 | 0.9713 |
| HistGradientBoosting | `before_tuning` | 18.923 | 25.041 | 0.9762 |
| **HistGradientBoosting (Winner)** | **`after_tuning`** | **18.616** | **24.491** | **0.9773** |

## Limitations & Fallback
- Products with fewer than `14` days of sales history use a cold-start fallback (`avg_daily_sales * 7`, or `reorder_level` if never sold) and are labeled `estimate`.
- Training data originates from a non-Kenyan retail dataset and does not include local public holidays or school-term calendars.
