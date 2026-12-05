from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from app import db
from app.ml.dataset import (
    FEATURE_COLUMNS,
    add_features_for_item,
    build_training_dataframe,
    compute_features_for_date,
    load_and_clean_csv,
)
from app.ml.train import time_based_split, train_and_evaluate
from app.models import Product, Sale, SaleItem, StockMovement, User
from app.services.forecast_service import (
    ForecastService,
    compute_days_until_stockout,
    compute_restock_quantity,
)


def test_missing_days_are_filled_with_zero(tmp_path):
    csv_path = tmp_path / "mini.csv"
    csv_path.write_text(
        "date,store,item,sales\n"
        "2024-01-01,1,1,10\n"
        "2024-01-03,1,1,14\n"
        "2024-01-03,1,1,14\n"
        "2024-01-04,1,1,-3\n",
        encoding="utf-8",
    )
    cleaned = load_and_clean_csv(csv_path, store_id=1, items=[1])
    assert len(cleaned) == 3  # Jan 1, Jan 2 (filled 0), Jan 3; Jan 4 negative dropped
    jan2 = cleaned[cleaned["date"] == pd.Timestamp("2024-01-02")]
    assert float(jan2["sales"].iloc[0]) == 0.0


def test_features_have_no_empty_values():
    sample_csv = Path(__file__).resolve().parents[1] / "data" / "sample.csv"
    cleaned = load_and_clean_csv(sample_csv)
    featured = build_training_dataframe(cleaned)
    assert not featured.empty
    assert featured[FEATURE_COLUMNS].isna().sum().sum() == 0


def test_lag_1_equals_yesterdays_sales():
    dates = pd.date_range("2024-01-01", periods=40, freq="D")
    series = pd.Series(range(1, 41), index=dates, dtype=float)
    target_date = pd.Timestamp("2024-02-05")
    feats = compute_features_for_date(series, target_date)
    yesterday_sales = float(series.loc[target_date - pd.Timedelta(days=1)])
    assert feats["lag_1"] == yesterday_sales


def test_live_features_match_training_features():
    dates = pd.date_range("2024-01-01", periods=45, freq="D")
    sales = [float((i * 3 + 5) % 20) for i in range(45)]
    item_df = pd.DataFrame({"date": dates, "store": 1, "item": 1, "sales": sales})
    featured = add_features_for_item(item_df).dropna(subset=FEATURE_COLUMNS)

    row = featured.iloc[5]
    series = pd.Series(sales, index=dates, dtype=float)
    live_feats = compute_features_for_date(series, row["date"])

    for col in FEATURE_COLUMNS:
        assert live_feats[col] == pytest.approx(float(row[col]), rel=1e-6)


def test_time_split_never_puts_future_dates_in_training():
    sample_csv = Path(__file__).resolve().parents[1] / "data" / "sample.csv"
    cleaned = load_and_clean_csv(sample_csv)
    featured = build_training_dataframe(cleaned)
    train_df, val_df = time_based_split(featured, train_ratio=0.8)
    assert train_df["date"].max() < val_df["date"].min()


def test_model_trains_and_saves_on_sample_data(tmp_path):
    sample_csv = Path(__file__).resolve().parents[1] / "data" / "sample.csv"
    model_path = tmp_path / "stock_model.joblib"
    metrics_path = tmp_path / "metrics.json"

    summary = train_and_evaluate(
        csv_path=sample_csv,
        model_path=model_path,
        metrics_path=metrics_path,
    )
    assert model_path.exists()
    assert metrics_path.exists()
    assert len(summary["models"]) == 5
    assert summary["best_metrics"]["mae"] >= 0


def test_restock_is_never_negative():
    assert compute_restock_quantity(predicted_demand=10, current_stock=50) == 0
    assert compute_restock_quantity(predicted_demand=-5, current_stock=0) == 0


def test_restock_formula_and_days_left_are_correct():
    assert compute_restock_quantity(predicted_demand=70, current_stock=40) == 44
    assert compute_days_until_stockout(predicted_demand=70, current_stock=40) == 4.0


def test_new_product_uses_fallback(app):
    with app.app_context():
        product = db.session.query(Product).filter_by(sku="TEST-001").first()
        forecast = ForecastService.predict_product(product)
        assert forecast["used_fallback"] is True
        assert forecast["predicted_demand"] == float(product.reorder_level)


def test_forecast_pages_require_login_and_render_when_authenticated(client, login, app):
    for path in ["/forecast/", "/forecast/1", "/forecast/predict", "/forecast/model", "/forecast/api/1"]:
        res = client.get(path)
        assert res.status_code == 302
        assert "/login" in res.headers["Location"]

    login()
    for path in ["/forecast/", "/forecast/1", "/forecast/predict", "/forecast/model", "/forecast/api/1"]:
        res = client.get(path)
        assert res.status_code == 200


def test_restock_button_adds_stock_and_logs_in_movement(client, login, app):
    with app.app_context():
        product = db.session.query(Product).filter_by(sku="TEST-001").first()
        admin = db.session.query(User).filter_by(email="admin@example.com").first()
        # Give product some sales so recommended_restock > 0
        sale = Sale(
            receipt_number="SS-TEST-HIST",
            total=100,
            payment_method="cash",
            user_id=admin.id,
            created_at=datetime.now(timezone.utc) - timedelta(days=2),
        )
        db.session.add(sale)
        db.session.flush()
        db.session.add(
            SaleItem(
                sale_id=sale.id,
                product_id=product.id,
                quantity=20,
                unit_price=10,
                subtotal=200,
            )
        )
        db.session.commit()
        product_id = product.id
        starting_qty = product.quantity

    login()
    res = client.post(
        f"/forecast/{product_id}/restock",
        data={"quantity": 15},
        follow_redirects=True,
    )
    assert res.status_code == 200

    with app.app_context():
        updated = db.session.get(Product, product_id)
        assert updated.quantity == starting_qty + 15
        movement = (
            StockMovement.query.filter_by(product_id=product_id, movement_type="IN")
            .order_by(StockMovement.id.desc())
            .first()
        )
        assert movement is not None
        assert movement.quantity == 15
        assert "ML recommended restock" in movement.reason
