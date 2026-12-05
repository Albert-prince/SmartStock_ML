from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from app.ml.dataset import (
    FEATURE_COLUMNS,
    ITEM_PRODUCT_MAP,
    TARGET_COLUMN,
    build_training_dataframe,
    load_and_clean_csv,
    resolve_dataset_path,
)


def run_eda(
    csv_path: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> dict:
    """Generate summary statistics and 6 EDA charts in reports/figures/."""
    root = Path(__file__).resolve().parents[2]
    src = Path(csv_path) if csv_path else resolve_dataset_path(root)
    out = Path(output_dir) if output_dir else root / "reports" / "figures"
    out.mkdir(parents=True, exist_ok=True)

    raw_df = pd.read_csv(src)
    raw_store1 = raw_df[(raw_df["store"] == 1) & (raw_df["item"].isin(range(1, 11)))]
    raw_missing = int(raw_store1.isna().sum().sum())

    cleaned = load_and_clean_csv(src)
    featured = build_training_dataframe(cleaned)

    cleaned["product_name"] = cleaned["item"].map(
        lambda i: ITEM_PRODUCT_MAP.get(int(i), (f"ITEM-{i}", f"Item {i}"))[1]
    )

    stats = {
        "row_count": int(len(cleaned)),
        "date_start": str(cleaned["date"].min().date()),
        "date_end": str(cleaned["date"].max().date()),
        "missing_values": raw_missing,
        "mean_daily_sales": round(float(cleaned["sales"].mean()), 2),
        "median_daily_sales": round(float(cleaned["sales"].median()), 2),
        "min_daily_sales": round(float(cleaned["sales"].min()), 2),
        "max_daily_sales": round(float(cleaned["sales"].max()), 2),
        "std_daily_sales": round(float(cleaned["sales"].std()), 2),
    }

    sns.set_theme(style="whitegrid")

    # 1. Sales over time with 30-day moving average
    daily_total = cleaned.groupby("date")["sales"].sum().sort_index()
    rolling_30 = daily_total.rolling(30, min_periods=1).mean()
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(daily_total.index, daily_total.values, alpha=0.4, label="Daily total sales")
    ax.plot(rolling_30.index, rolling_30.values, color="#1d4ed8", linewidth=2, label="30-day average")
    ax.set_title("Total Daily Sales Over Time (with 30-Day Moving Average)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Units Sold")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out / "sales_over_time.png", dpi=150)
    plt.close(fig)

    # 2. Average sales by day of week
    dow_df = cleaned.copy()
    dow_df["dow"] = dow_df["date"].dt.day_name()
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.barplot(data=dow_df, x="dow", y="sales", order=order, errorbar=None, ax=ax, color="#2563eb")
    ax.set_title("Average Daily Sales by Day of Week")
    ax.set_xlabel("Day of Week")
    ax.set_ylabel("Average Units Sold")
    plt.xticks(rotation=20)
    fig.tight_layout()
    fig.savefig(out / "sales_by_dayofweek.png", dpi=150)
    plt.close(fig)

    # 3. Average sales by month (seasonality)
    month_df = cleaned.copy()
    month_df["month"] = month_df["date"].dt.month
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.lineplot(data=month_df, x="month", y="sales", errorbar=None, marker="o", ax=ax, color="#059669")
    ax.set_title("Average Daily Sales by Month (Seasonality)")
    ax.set_xlabel("Month")
    ax.set_ylabel("Average Units Sold")
    ax.set_xticks(range(1, 13))
    fig.tight_layout()
    fig.savefig(out / "sales_by_month.png", dpi=150)
    plt.close(fig)

    # 4. Histogram of daily sales
    fig, ax = plt.subplots(figsize=(8, 4))
    sns.histplot(cleaned["sales"], bins=30, kde=True, ax=ax, color="#0284c7")
    ax.set_title("Distribution of Daily Product Sales")
    ax.set_xlabel("Daily Units Sold")
    ax.set_ylabel("Frequency")
    fig.tight_layout()
    fig.savefig(out / "daily_sales_histogram.png", dpi=150)
    plt.close(fig)

    # 5. Box plot of sales per product
    fig, ax = plt.subplots(figsize=(10, 5))
    sns.boxplot(data=cleaned, x="product_name", y="sales", ax=ax)
    ax.set_title("Daily Sales Distribution per Product")
    ax.set_xlabel("Product")
    ax.set_ylabel("Daily Units Sold")
    plt.xticks(rotation=30, ha="right")
    fig.tight_layout()
    fig.savefig(out / "sales_boxplot_per_product.png", dpi=150)
    plt.close(fig)

    # 6. Correlation heatmap of engineered features + target
    corr_cols = [*FEATURE_COLUMNS, TARGET_COLUMN]
    corr = featured[corr_cols].corr()
    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", center=0, ax=ax)
    ax.set_title("Feature & Target Correlation Heatmap")
    fig.tight_layout()
    fig.savefig(out / "feature_correlation_heatmap.png", dpi=150)
    plt.close(fig)

    with open(out / "eda_summary.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    return stats
