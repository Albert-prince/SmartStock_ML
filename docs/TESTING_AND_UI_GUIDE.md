# SmartStock ML — UI & Testing Guide

## UI Overview
- **Layout (`app/templates/base.html` & `app/static/css/style.css`):** Workspace sidebar navigation, desktop topbar with product search, and responsive mobile navbar.
- **Dashboard (`app/templates/main/dashboard.html`):**
  - 4 KPI cards (`Total Revenue`, `Total Orders`, `Units in Stock`, `Low Stock Alerts`)
  - 7-day `Sales Overview` spline chart & `Stock Distribution` doughnut chart (`Chart.js`)
  - `Top Selling Products`, `Recent Sales`, `Demand Forecasting` restock panel, and `Low-stock alerts`
- **Forecast Templates (`app/templates/forecast/`):** `index.html`, `product.html`, `predict.html`, `model.html`

## Automated Test Suite (`pytest`)
Run all tests locally:

```powershell
.\.venv\Scripts\pytest.exe
```

Current suite: **17 passing tests** across 4 test files:
- `tests/test_auth.py` (2 tests) — Login success and failure
- `tests/test_products.py` (2 tests) — Admin product creation, preventing negative stock adjustments
- `tests/test_sales.py` (2 tests) — Sale stock deduction & totals, rejecting overselling above stock
- `tests/test_forecast.py` (11 tests):
  1. Missing days filled with `0`
  2. No `NaN` values in engineered features
  3. `lag_1` equals yesterday's sales
  4. Live inference features match training features (`compute_features_for_date` vs. `add_features_for_item`)
  5. Chronological split never places future dates in training
  6. End-to-end training & artifact saving on `data/sample.csv`
  7. Restock quantity is never negative
  8. Exact restock & stockout math (`70` predicted, `40` in stock → `44` restock, `4.0` days left)
  9. Cold-start fallback for new products (`used_fallback=True`)
  10. Auth protection and `200 OK` rendering on all `/forecast/*` routes
  11. One-click restock updates stock and logs an `IN` `StockMovement`
