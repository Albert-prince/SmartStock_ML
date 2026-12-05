from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

FEATURE_COLUMNS = [
    "lag_1",
    "lag_7",
    "lag_14",
    "rolling_mean_7",
    "rolling_mean_14",
    "rolling_mean_30",
    "rolling_std_7",
    "day_of_week",
    "is_weekend",
    "month",
    "day_of_month",
]

TARGET_COLUMN = "target_next_7_days"

ITEM_PRODUCT_MAP = {
    1: ("RICE-2KG", "Rice 2kg", "Groceries", 180.0, 240.0, 25),
    2: ("SUGAR-1KG", "Sugar 1kg", "Groceries", 130.0, 175.0, 20),
    3: ("MILK-500", "Fresh Milk 500ml", "Dairy", 50.0, 70.0, 30),
    4: ("BREAD-400", "White Bread 400g", "Bakery", 48.0, 65.0, 25),
    5: ("OIL-1L", "Cooking Oil 1L", "Groceries", 260.0, 340.0, 15),
    6: ("TEA-250", "Tea Leaves 250g", "Beverages", 140.0, 195.0, 15),
    7: ("FLOUR-2KG", "Maize Flour 2kg", "Groceries", 150.0, 200.0, 20),
    8: ("SOAP-125", "Bath Soap 125g", "Personal Care", 65.0, 95.0, 18),
    9: ("SALT-500", "Table Salt 500g", "Groceries", 25.0, 40.0, 20),
    10: ("SODA-500", "Soda 500ml", "Beverages", 45.0, 70.0, 24),
}


def resolve_dataset_path(project_root: Path | None = None) -> Path:
    root = project_root or Path(__file__).resolve().parents[2]
    raw_path = root / "data" / "raw" / "train.csv"
    if raw_path.exists():
        return raw_path
    sample_path = root / "data" / "sample.csv"
    if sample_path.exists():
        return sample_path
    raise FileNotFoundError("Neither data/raw/train.csv nor data/sample.csv was found.")


def load_and_clean_csv(
    csv_path: Path | str,
    store_id: int = 1,
    items: Iterable[int] = tuple(range(1, 11)),
) -> pd.DataFrame:
    """Load raw Kaggle-format sales CSV, clean duplicates/negatives, and fill missing dates with 0."""
    df = pd.read_csv(csv_path)
    df["date"] = pd.to_datetime(df["date"])
    df = df[(df["store"] == store_id) & (df["item"].isin(list(items)))].copy()
    df = df.drop_duplicates(subset=["date", "store", "item"], keep="last")
    df = df[df["sales"] >= 0]

    if df.empty:
        return pd.DataFrame(columns=["date", "store", "item", "sales"])

    min_date = df["date"].min()
    max_date = df["date"].max()
    all_dates = pd.date_range(min_date, max_date, freq="D")

    filled_frames = []
    for item_id, group in df.groupby("item"):
        daily = (
            group.groupby("date")["sales"]
            .sum()
            .reindex(all_dates, fill_value=0)
            .rename_axis("date")
            .reset_index()
        )
        daily["store"] = store_id
        daily["item"] = int(item_id)
        daily["sales"] = daily["sales"].astype(float)
        filled_frames.append(daily[["date", "store", "item", "sales"]])

    cleaned = pd.concat(filled_frames, ignore_index=True)
    return cleaned.sort_values(["item", "date"]).reset_index(drop=True)


def add_features_for_item(item_df: pd.DataFrame) -> pd.DataFrame:
    """Add strictly past-only lag, rolling, and calendar features plus 7-day forward target."""
    df = item_df.sort_values("date").copy()
    sales = df["sales"].astype(float)
    past_sales = sales.shift(1)

    df["lag_1"] = sales.shift(1)
    df["lag_7"] = sales.shift(7)
    df["lag_14"] = sales.shift(14)

    df["rolling_mean_7"] = past_sales.rolling(window=7, min_periods=7).mean()
    df["rolling_mean_14"] = past_sales.rolling(window=14, min_periods=14).mean()
    df["rolling_mean_30"] = past_sales.rolling(window=30, min_periods=30).mean()
    df["rolling_std_7"] = past_sales.rolling(window=7, min_periods=7).std(ddof=0)

    df["day_of_week"] = df["date"].dt.dayofweek
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    df["month"] = df["date"].dt.month
    df["day_of_month"] = df["date"].dt.day

    # Target: total units sold over [t, t+6] (the next 7 days starting at date t)
    df[TARGET_COLUMN] = sales.rolling(window=7).sum().shift(-6)
    return df


def build_training_dataframe(cleaned_df: pd.DataFrame) -> pd.DataFrame:
    """Build complete feature+target DataFrame across all items, dropping incomplete edge rows."""
    frames = [add_features_for_item(group) for _, group in cleaned_df.groupby("item")]
    if not frames:
        return pd.DataFrame(columns=["date", "store", "item", "sales", *FEATURE_COLUMNS, TARGET_COLUMN])
    featured = pd.concat(frames, ignore_index=True)
    featured = featured.dropna(subset=[*FEATURE_COLUMNS, TARGET_COLUMN]).reset_index(drop=True)
    return featured


def compute_features_for_date(
    daily_sales: pd.Series,
    target_date: date | datetime | pd.Timestamp,
) -> dict[str, float]:
    """
    Compute the exact same FEATURE_COLUMNS dict for a single target_date using only
    dates strictly before target_date. Missing days are treated as 0.
    """
    ts = pd.Timestamp(target_date).normalize()
    series = daily_sales.copy()
    series.index = pd.to_datetime(series.index).normalize()
    series = series.groupby(level=0).sum()

    def val_at(days_back: int) -> float:
        return float(series.get(ts - pd.Timedelta(days=days_back), 0.0))

    past_30 = np.array([val_at(k) for k in range(1, 31)], dtype=float)
    past_14 = past_30[:14]
    past_7 = past_30[:7]

    dow = int(ts.dayofweek)
    return {
        "lag_1": float(past_30[0]),
        "lag_7": float(past_30[6]),
        "lag_14": float(past_30[13]),
        "rolling_mean_7": float(np.mean(past_7)),
        "rolling_mean_14": float(np.mean(past_14)),
        "rolling_mean_30": float(np.mean(past_30)),
        "rolling_std_7": float(np.std(past_7, ddof=0)),
        "day_of_week": float(dow),
        "is_weekend": float(1 if dow >= 5 else 0),
        "month": float(ts.month),
        "day_of_month": float(ts.day),
    }


def get_product_daily_sales_series(product_id: int, days: int = 35) -> tuple[pd.Series, int]:
    """
    Query live SaleItem + Sale rows for a SmartStock product over the past `days` days.
    Returns (daily_series_indexed_by_date, active_history_days).
    """
    from app import db
    from app.models import Sale, SaleItem

    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=days)

    rows = (
        db.session.query(Sale.created_at, SaleItem.quantity)
        .join(SaleItem, Sale.id == SaleItem.sale_id)
        .filter(SaleItem.product_id == product_id)
        .filter(Sale.created_at >= datetime.combine(start_date, datetime.min.time()))
        .all()
    )

    if not rows:
        idx = pd.date_range(start_date, today - timedelta(days=1), freq="D")
        return pd.Series(0.0, index=idx), 0

    df = pd.DataFrame(rows, columns=["created_at", "quantity"])
    df["date"] = pd.to_datetime(df["created_at"]).dt.normalize()
    daily = df.groupby("date")["quantity"].sum()

    first_sale_date = daily.index.min().date()
    history_span_days = (today - first_sale_date).days

    idx = pd.date_range(start_date, today - timedelta(days=1), freq="D")
    daily = daily.reindex(idx, fill_value=0.0).astype(float)
    return daily, history_span_days


def create_sample_csv(raw_csv: Path, sample_csv: Path, days: int = 180) -> Path:
    """Create a compact sample CSV (last `days` days of store 1, items 1..10) for Git/CI tests."""
    df = pd.read_csv(raw_csv)
    df["date"] = pd.to_datetime(df["date"])
    sub = df[(df["store"] == 1) & (df["item"].isin(range(1, 11)))].copy()
    cutoff = sub["date"].max() - pd.Timedelta(days=days - 1)
    sub = sub[sub["date"] >= cutoff].sort_values(["item", "date"])
    sample_csv.parent.mkdir(parents=True, exist_ok=True)
    sub.to_csv(sample_csv, index=False)
    return sample_csv
