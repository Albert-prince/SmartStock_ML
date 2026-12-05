# SmartStock ML — Team Contributions & Assignment Checklist

## Group Members & Roles

| Member | Role | Primary Ownership |
|---|---|---|
| Member 1 | Project & Requirements Lead | Problem definition, user stories (`SS-11`–`SS-13`), documentation, presentation coordination |
| Member 2 | Data & EDA Engineer | Dataset cleaning, `app/ml/dataset.py`, `app/ml/eda.py`, `seed-sales-history`, `reports/figures/` |
| Member 3 | ML Engineer | Feature engineering, `app/ml/train.py`, chronological split, `RandomizedSearchCV` tuning, `metrics.json` |
| Member 4 | Backend & DevOps Engineer | `ForecastService`, `app/forecast/routes.py`, `app/cli.py`, `render.yaml`, Render deployment |
| Member 5 | Frontend & QA Engineer | Sidebar dashboard UI, Chart.js visualizations, forecast templates, `tests/test_forecast.py`, CI |

## Assignment 4 Requirement Mapping

| Requirement | Implementation in SmartStock ML | Status |
|---|---|---|
| 1. Practical problem & impact | Restock demand prediction to prevent stock-outs and overstocking (`docs/REQUIREMENTS.md`) | Complete |
| 2. Data collection, cleaning & EDA | Store 1 Items 1–10 (`18,260` rows), zero-filled missing days, 6 charts in `reports/figures/` | Complete |
| 3. Regression model trained in Python | 5-way comparison in `scikit-learn` (`app/ml/train.py`) | Complete |
| 4. Validation & hyperparameter tuning | Chronological 80/20 split, `MAE`/`RMSE`/`R²`, `RandomizedSearchCV` + `TimeSeriesSplit` | Complete |
| 5. Model deployed inside web app | Live predictions on `/`, `/forecast/`, `/forecast/<id>`, `/forecast/predict`, `/forecast/model` | Complete |
| 6. Tests, online deployment & slides | `17` passing `pytest` tests, Render live URL, presentation & walkthrough docs | Complete |
