# SmartStock ML — Backend API & Deployment Guide

## Architecture Summary
- **Entry Point:** `run.py` (`create_app()` in `app/__init__.py`)
- **Blueprints:** `auth_bp`, `main_bp`, `products_bp`, `suppliers_bp`, `sales_bp`, `forecast_bp`
- **Services:** `InventoryService`, `SalesService`, `ForecastService`

## Forecast Endpoints (`app/forecast/routes.py`)

| Route | Method | Auth | Description |
|---|---|---|---|
| `/forecast/` | `GET` | `@login_required` | All products sorted by `Urgent` / `Soon` / `OK` with Stock vs. Demand chart |
| `/forecast/<product_id>` | `GET` | `@login_required` | 30-day sales history vs. predicted daily average chart |
| `/forecast/<product_id>/restock` | `POST` | `@admin_required` | Applies `InventoryService.adjust_stock(..., "ML recommended restock")` |
| `/forecast/predict` | `GET`, `POST` | `@login_required` | Interactive What-If daily sales predictor |
| `/forecast/model` | `GET` | `@login_required` | Model comparison table and MAE chart from `instance/metrics.json` |
| `/forecast/api/<product_id>` | `GET` | `@login_required` | JSON forecast payload for a single product |

## Restock & Stockout Formulas (`app/services/forecast_service.py`)
- `days_until_stockout = round(current_stock / (predicted_demand / 7.0), 1)`
- `recommended_restock = max(0, ceil(1.2 * predicted_demand - current_stock))`

## Render Deployment (`render.yaml` & `Procfile`)
- **Live URL:** `https://smartstock-ml.onrender.com`
- **Build Command:** `pip install -r requirements.txt && flask --app run train-stock-model && flask --app run seed-demo && flask --app run seed-sales-history`
- **Start Command:** `gunicorn run:app`
- **Demo Admin Login:** `admin@smartstock.local` / `Admin123!`
