from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import joblib
import pandas as pd

from app.ml.dataset import (
    FEATURE_COLUMNS,
    compute_features_for_date,
    get_product_daily_sales_series,
)
from app.models import Product

_MODEL_CACHE: dict | None = None
_MODEL_PATH_CACHE: Path | None = None


def default_model_path() -> Path:
    return Path(__file__).resolve().parents[2] / "instance" / "stock_model.joblib"


def default_metrics_path() -> Path:
    return Path(__file__).resolve().parents[2] / "instance" / "metrics.json"


def compute_restock_quantity(
    predicted_demand: float,
    current_stock: int,
    safety_factor: float = 1.2,
) -> int:
    """Return max(0, ceil(1.2 * predicted_demand - current_stock))."""
    raw = safety_factor * max(0.0, float(predicted_demand)) - int(current_stock)
    return max(0, int(math.ceil(raw)))


def compute_days_until_stockout(
    predicted_demand: float,
    current_stock: int,
) -> float | None:
    """Return estimated days until stockout, or None when predicted demand is <= 0."""
    if predicted_demand <= 0:
        return None
    daily_rate = float(predicted_demand) / 7.0
    if daily_rate <= 0:
        return None
    return round(max(0, int(current_stock)) / daily_rate, 1)


def classify_status(days_until_stockout: float | None, recommended_restock: int, product: Product) -> str:
    if days_until_stockout is not None and days_until_stockout <= 3:
        return "urgent"
    if (days_until_stockout is not None and days_until_stockout <= 7) or recommended_restock > 0:
        if product.quantity <= product.reorder_level:
            return "urgent"
        return "soon"
    return "ok"


class ForecastService:
    @staticmethod
    def load_model(model_path: Path | None = None, force_reload: bool = False) -> dict | None:
        global _MODEL_CACHE, _MODEL_PATH_CACHE
        path = model_path or default_model_path()
        if not force_reload and _MODEL_CACHE is not None and _MODEL_PATH_CACHE == path:
            return _MODEL_CACHE
        if not path.exists():
            return None
        _MODEL_CACHE = joblib.load(path)
        _MODEL_PATH_CACHE = path
        return _MODEL_CACHE

    @staticmethod
    def load_metrics(metrics_path: Path | None = None) -> dict | None:
        path = metrics_path or default_metrics_path()
        if not path.exists():
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    @classmethod
    def predict_product(cls, product: Product, model_path: Path | None = None) -> dict:
        today = datetime.now(timezone.utc).date()
        daily_series, history_span_days = get_product_daily_sales_series(product.id, days=35)
        bundle = cls.load_model(model_path=model_path)

        total_sold_recent = float(daily_series.sum())
        used_fallback = history_span_days < 14 or bundle is None

        if used_fallback:
            if total_sold_recent > 0 and history_span_days > 0:
                avg_daily = total_sold_recent / max(1, min(history_span_days, 35))
                predicted_demand = round(avg_daily * 7.0, 1)
            else:
                predicted_demand = float(max(0, product.reorder_level))
        else:
            features = compute_features_for_date(daily_series, today)
            X = pd.DataFrame([features], columns=bundle.get("feature_columns", FEATURE_COLUMNS))
            raw_pred = float(bundle["model"].predict(X)[0])
            predicted_demand = round(max(0.0, raw_pred), 1)

        days_left = compute_days_until_stockout(predicted_demand, product.quantity)
        restock = compute_restock_quantity(predicted_demand, product.quantity)
        status = classify_status(days_left, restock, product)

        return {
            "product": product,
            "product_id": product.id,
            "current_stock": product.quantity,
            "predicted_demand": predicted_demand,
            "days_until_stockout": days_left,
            "recommended_restock": restock,
            "used_fallback": used_fallback,
            "status": status,
            "history_days": history_span_days,
            "daily_history": [
                {"date": str(d.date()), "sales": float(v)}
                for d, v in daily_series.tail(30).items()
            ],
        }

    @classmethod
    def predict_all_products(cls, model_path: Path | None = None) -> list[dict]:
        products = Product.query.order_by(Product.name.asc()).all()
        predictions = [cls.predict_product(p, model_path=model_path) for p in products]
        priority = {"urgent": 0, "soon": 1, "ok": 2}
        predictions.sort(
            key=lambda item: (
                priority.get(item["status"], 3),
                item["days_until_stockout"] if item["days_until_stockout"] is not None else 9999.0,
                -item["recommended_restock"],
            )
        )
        return predictions

    @classmethod
    def predict_what_if(
        cls,
        recent_daily_sales: list[float],
        current_stock: int,
        target_date: date | None = None,
        model_path: Path | None = None,
    ) -> dict:
        ref_date = target_date or datetime.now(timezone.utc).date()
        # Pad or trim to 30 days ending yesterday
        cleaned = [max(0.0, float(v)) for v in recent_daily_sales]
        if not cleaned:
            cleaned = [0.0]
        if len(cleaned) < 30:
            avg = sum(cleaned) / len(cleaned)
            padded = [avg] * (30 - len(cleaned)) + cleaned
        else:
            padded = cleaned[-30:]

        dates = pd.date_range(ref_date - timedelta(days=30), ref_date - timedelta(days=1), freq="D")
        series = pd.Series(padded, index=dates, dtype=float)
        bundle = cls.load_model(model_path=model_path)

        used_fallback = bundle is None
        if used_fallback:
            predicted_demand = round((sum(cleaned[-7:]) / min(7, len(cleaned))) * 7.0, 1)
        else:
            features = compute_features_for_date(series, ref_date)
            X = pd.DataFrame([features], columns=bundle.get("feature_columns", FEATURE_COLUMNS))
            predicted_demand = round(max(0.0, float(bundle["model"].predict(X)[0])), 1)

        days_left = compute_days_until_stockout(predicted_demand, current_stock)
        restock = compute_restock_quantity(predicted_demand, current_stock)
        return {
            "predicted_demand": predicted_demand,
            "days_until_stockout": days_left,
            "recommended_restock": restock,
            "used_fallback": used_fallback,
        }
