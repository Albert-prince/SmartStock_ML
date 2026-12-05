from datetime import datetime, timedelta, timezone

from flask import Blueprint, render_template
from flask_login import login_required
from sqlalchemy import func

from app import db
from app.models import Product, Sale, SaleItem
from app.services.forecast_service import ForecastService

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
@login_required
def dashboard():
    today = datetime.now(timezone.utc).date()
    start_of_day = datetime.combine(today, datetime.min.time())
    products_count = Product.query.count()
    total_units = int(db.session.query(func.coalesce(func.sum(Product.quantity), 0)).scalar() or 0)
    low_stock_products = Product.query.filter(
        Product.quantity > 0,
        Product.quantity <= Product.reorder_level,
    ).all()
    out_of_stock_count = Product.query.filter(Product.quantity <= 0).count()
    in_stock_count = max(0, products_count - len(low_stock_products) - out_of_stock_count)
    total_for_pct = max(1, products_count)
    stock_distribution = {
        "in_stock": in_stock_count,
        "low_stock": len(low_stock_products),
        "out_of_stock": out_of_stock_count,
        "in_stock_pct": round(in_stock_count * 100 / total_for_pct),
        "low_stock_pct": round(len(low_stock_products) * 100 / total_for_pct),
        "out_of_stock_pct": round(out_of_stock_count * 100 / total_for_pct),
    }

    total_revenue = db.session.query(func.coalesce(func.sum(Sale.total), 0)).scalar()
    total_orders = Sale.query.count()
    todays_orders = Sale.query.filter(Sale.created_at >= start_of_day).count()
    todays_revenue = float(
        db.session.query(func.coalesce(func.sum(Sale.total), 0))
        .filter(Sale.created_at >= start_of_day)
        .scalar()
        or 0
    )

    # Last 7 days daily revenue series
    seven_days_ago = today - timedelta(days=6)
    recent_7d_sales = (
        Sale.query.filter(Sale.created_at >= datetime.combine(seven_days_ago, datetime.min.time())).all()
    )
    daily_totals = {seven_days_ago + timedelta(days=i): 0.0 for i in range(7)}
    for sale in recent_7d_sales:
        d = sale.created_at.date()
        if d in daily_totals:
            daily_totals[d] += float(sale.total or 0)

    sales_7d_labels = [d.strftime("%a") for d in sorted(daily_totals)]
    sales_7d_values = [round(daily_totals[d], 2) for d in sorted(daily_totals)]
    revenue_7d = round(sum(sales_7d_values), 2)

    top_selling = (
        db.session.query(
            Product.id,
            Product.name,
            Product.sku,
            Product.quantity,
            func.coalesce(func.sum(SaleItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(SaleItem.subtotal), 0).label("sales_revenue"),
        )
        .join(SaleItem, Product.id == SaleItem.product_id)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(Sale.created_at >= datetime.combine(seven_days_ago, datetime.min.time()))
        .group_by(Product.id, Product.name, Product.sku, Product.quantity)
        .order_by(func.sum(SaleItem.quantity).desc())
        .limit(5)
        .all()
    )

    recent_sales = Sale.query.order_by(Sale.created_at.desc()).limit(5).all()
    all_forecasts = ForecastService.predict_all_products()
    restock_soon = [
        item
        for item in all_forecasts
        if (item["days_until_stockout"] is not None and item["days_until_stockout"] <= 7)
        or item["recommended_restock"] > 0
    ][:4]

    return render_template(
        "main/dashboard.html",
        products_count=products_count,
        total_units=total_units,
        low_stock_products=low_stock_products,
        stock_distribution=stock_distribution,
        total_revenue=total_revenue,
        total_orders=total_orders,
        todays_orders=todays_orders,
        todays_revenue=todays_revenue,
        sales_7d_labels=sales_7d_labels,
        sales_7d_values=sales_7d_values,
        revenue_7d=revenue_7d,
        top_selling=top_selling,
        recent_sales=recent_sales,
        restock_soon=restock_soon,
    )
