from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required

from app import db
from app.decorators import admin_required
from app.models import Product
from app.services.forecast_service import ForecastService
from app.services.inventory_service import InventoryError, InventoryService

forecast_bp = Blueprint("forecast", __name__)


@forecast_bp.route("/")
@login_required
def index():
    predictions = ForecastService.predict_all_products()
    return render_template("forecast/index.html", predictions=predictions)


@forecast_bp.route("/<int:product_id>")
@login_required
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)
    forecast = ForecastService.predict_product(product)
    return render_template("forecast/product.html", forecast=forecast)


@forecast_bp.route("/<int:product_id>/restock", methods=["POST"])
@login_required
@admin_required
def restock(product_id):
    product = db.get_or_404(Product, product_id)
    forecast = ForecastService.predict_product(product)
    qty = request.form.get("quantity", type=int)
    if qty is None:
        qty = forecast["recommended_restock"]

    if qty <= 0:
        flash(f"{product.name} does not need restocking right now.", "info")
        return redirect(request.referrer or url_for("forecast.index"))

    try:
        InventoryService.adjust_stock(product, qty, "ML recommended restock")
        db.session.commit()
        flash(f"Restocked {product.name} by +{qty} units (ML recommended restock).", "success")
    except InventoryError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(request.referrer or url_for("forecast.index"))


@forecast_bp.route("/predict", methods=["GET", "POST"])
@login_required
def predict_what_if():
    result = None
    sales_text = "10, 12, 9, 11, 14, 15, 13"
    current_stock = 30

    if request.method == "POST":
        sales_text = request.form.get("recent_sales", "").strip()
        current_stock = request.form.get("current_stock", type=int)
        if current_stock is None or current_stock < 0:
            flash("Current stock must be 0 or greater.", "danger")
            return render_template(
                "forecast/predict.html",
                result=None,
                sales_text=sales_text,
                current_stock=current_stock or 0,
            )

        try:
            parsed = [float(x.strip()) for x in sales_text.replace("\n", ",").split(",") if x.strip()]
            if not parsed:
                raise ValueError("Enter at least one daily sales number.")
        except ValueError:
            flash("Please enter comma-separated numbers for recent daily sales.", "danger")
            return render_template(
                "forecast/predict.html",
                result=None,
                sales_text=sales_text,
                current_stock=current_stock,
            )

        result = ForecastService.predict_what_if(parsed, current_stock)

    return render_template(
        "forecast/predict.html",
        result=result,
        sales_text=sales_text,
        current_stock=current_stock,
    )


@forecast_bp.route("/model")
@login_required
def model_performance():
    metrics = ForecastService.load_metrics()
    return render_template("forecast/model.html", metrics=metrics)


@forecast_bp.route("/api/<int:product_id>")
@login_required
def api_product_forecast(product_id):
    product = db.get_or_404(Product, product_id)
    forecast = ForecastService.predict_product(product)
    return jsonify(
        {
            "product_id": forecast["product_id"],
            "product_name": product.name,
            "current_stock": forecast["current_stock"],
            "predicted_demand": forecast["predicted_demand"],
            "days_until_stockout": forecast["days_until_stockout"],
            "recommended_restock": forecast["recommended_restock"],
            "used_fallback": forecast["used_fallback"],
            "status": forecast["status"],
            "daily_history": forecast["daily_history"],
        }
    )
