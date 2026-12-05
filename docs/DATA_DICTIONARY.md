# SmartStock ML — Data Dictionary & EDA Summary

## Dataset Source

- **Source:** Kaggle Store Item Demand Forecasting Challenge (`train.csv`)
- **Subset Used:** Store `1`, Items `1–10` (`2013-01-01` to `2017-12-31`)
- **CI / Repo Sample:** `data/sample.csv` (last 180 days of Store 1, Items 1–10)

## Cleaning Rules (`app/ml/dataset.py`)

1. Filter rows to `store == 1` and `item` in `1..10`.
2. Drop duplicate `(date, store, item)` entries and remove negative `sales` values.
3. Reindex every product across the full daily calendar and fill missing days with `0`.

## Summary Statistics (`reports/figures/eda_summary.json`)

- **Total rows:** `18,260`
- **Date range:** `2013-01-01` to `2017-12-31`
- **Missing values:** `0`
- **Mean daily sales:** `43.11` units
- **Median daily sales:** `41.0` units
- **Min / Max daily sales:** `3.0` / `137.0` units
- **Standard deviation:** `22.73` units

## Product Mapping (`ITEM_PRODUCT_MAP`)

| Item ID | SKU         | Product Name     | Category      | Reorder Level |
| ------: | ----------- | ---------------- | ------------- | ------------: |
|       1 | `RICE-2KG`  | Rice 2kg         | Groceries     |            25 |
|       2 | `SUGAR-1KG` | Sugar 1kg        | Groceries     |            20 |
|       3 | `MILK-500`  | Fresh Milk 500ml | Dairy         |            30 |
|       4 | `BREAD-400` | White Bread 400g | Bakery        |            25 |
|       5 | `OIL-1L`    | Cooking Oil 1L   | Groceries     |            15 |
|       6 | `TEA-250`   | Tea Leaves 250g  | Beverages     |            15 |
|       7 | `FLOUR-2KG` | Maize Flour 2kg  | Groceries     |            20 |
|       8 | `SOAP-125`  | Bath Soap 125g   | Personal Care |            18 |
|       9 | `SALT-500`  | Table Salt 500g  | Groceries     |            20 |
|      10 | `SODA-500`  | Soda 500ml       | Beverages     |            24 |

## Generated EDA Charts (`reports/figures/`)

- `sales_over_time.png` — Total daily sales with 30-day moving average
- `sales_by_dayofweek.png` — Average sales by weekday (weekend peak)
- `sales_by_month.png` — Monthly seasonality curve
- `daily_sales_histogram.png` — Distribution of daily product sales
- `sales_boxplot_per_product.png` — Spread and outliers per product
- `feature_correlation_heatmap.png` — Correlation matrix of all 11 features and target
