from datetime import datetime, timedelta, timezone
from decimal import Decimal

import click
from flask.cli import with_appcontext

from app import db
from app.models import Category, Product, Sale, SaleItem, StockMovement, Supplier, User


def register_commands(app):
    @app.cli.command("seed-demo")
    @with_appcontext
    def seed_demo():
        if User.query.filter_by(email="admin@smartstock.local").first():
            click.echo("Demo data already exists.")
            return

        admin = User(name="Demo Admin", email="admin@smartstock.local", role="admin")
        admin.set_password("Admin123!")

        electronics = Category(name="Electronics")
        accessories = Category(name="Accessories")
        supplier = Supplier(
            name="Metro Wholesale",
            phone="+1 555 0100",
            email="sales@metrowholesale.example",
            address="100 Market Street",
        )

        products = [
            Product(
                sku="KB-001",
                name="Wireless Keyboard",
                cost_price=18,
                selling_price=29.99,
                quantity=20,
                reorder_level=5,
                category=accessories,
                supplier=supplier,
            ),
            Product(
                sku="MS-001",
                name="Optical Mouse",
                cost_price=8,
                selling_price=14.99,
                quantity=30,
                reorder_level=8,
                category=accessories,
                supplier=supplier,
            ),
            Product(
                sku="SP-001",
                name="Portable Speaker",
                cost_price=22,
                selling_price=39.99,
                quantity=10,
                reorder_level=3,
                category=electronics,
                supplier=supplier,
            ),
        ]

        db.session.add_all([admin, electronics, accessories, supplier, *products])
        db.session.commit()
        click.echo("Demo data created. Login: admin@smartstock.local / Admin123!")

    @app.cli.command("seed-sales-history")
    @click.option("--days", default=90, show_default=True, help="Number of historical days to seed.")
    @with_appcontext
    def seed_sales_history(days):
        """Seed the last N days of dataset sales into Product, Sale, SaleItem, and StockMovement."""
        from app.ml.dataset import ITEM_PRODUCT_MAP, load_and_clean_csv, resolve_dataset_path

        admin = User.query.filter_by(email="admin@smartstock.local").first()
        if not admin:
            admin = User(name="Demo Admin", email="admin@smartstock.local", role="admin")
            admin.set_password("Admin123!")
            db.session.add(admin)
            db.session.flush()

        supplier = Supplier.query.first()
        if not supplier:
            supplier = Supplier(
                name="Metro Wholesale",
                phone="+254 700 000100",
                email="sales@metrowholesale.example",
                address="100 Market Street",
            )
            db.session.add(supplier)
            db.session.flush()

        if Sale.query.filter(Sale.receipt_number.like("HIST-%")).first():
            click.echo("Historical sales data already seeded.")
            return

        csv_path = resolve_dataset_path()
        cleaned = load_and_clean_csv(csv_path)
        max_date = cleaned["date"].max()
        cutoff = max_date - timedelta(days=days - 1)
        recent = cleaned[cleaned["date"] >= cutoff].copy()

        category_cache = {c.name: c for c in Category.query.all()}
        product_by_item = {}
        for item_id, (sku, name, cat_name, cost, price, reorder) in ITEM_PRODUCT_MAP.items():
            product = Product.query.filter_by(sku=sku).first()
            if not product:
                category = category_cache.get(cat_name)
                if not category:
                    category = Category(name=cat_name)
                    db.session.add(category)
                    db.session.flush()
                    category_cache[cat_name] = category
                initial_qty_map = {3: 12, 4: 8}
                product = Product(
                    sku=sku,
                    name=name,
                    cost_price=Decimal(str(cost)),
                    selling_price=Decimal(str(price)),
                    quantity=initial_qty_map.get(item_id, max(reorder, 40)),
                    reorder_level=reorder,
                    category=category,
                    supplier=supplier,
                )
                db.session.add(product)
                db.session.flush()
            product_by_item[item_id] = product

        today = datetime.now(timezone.utc).date()
        date_offset = today - timedelta(days=1) - max_date.date()

        sales_created = 0
        for sale_date, day_group in recent.groupby("date"):
            mapped_date = sale_date.date() + date_offset
            created_dt = datetime.combine(mapped_date, datetime.min.time()) + timedelta(hours=14)
            total = Decimal("0.00")
            sale = Sale(
                receipt_number=f"HIST-{mapped_date:%Y%m%d}",
                total=Decimal("0.00"),
                payment_method="cash",
                user_id=admin.id,
                created_at=created_dt,
                updated_at=created_dt,
            )
            db.session.add(sale)
            db.session.flush()

            for row in day_group.itertuples(index=False):
                qty = int(row.sales)
                if qty <= 0:
                    continue
                product = product_by_item.get(int(row.item))
                if not product:
                    continue
                unit_price = Decimal(product.selling_price)
                subtotal = unit_price * qty
                total += subtotal
                db.session.add(
                    SaleItem(
                        sale_id=sale.id,
                        product_id=product.id,
                        quantity=qty,
                        unit_price=unit_price,
                        subtotal=subtotal,
                    )
                )
                db.session.add(
                    StockMovement(
                        product_id=product.id,
                        movement_type="OUT",
                        quantity=qty,
                        reason=f"Historical sale {sale.receipt_number}",
                        created_at=created_dt,
                    )
                )
            sale.total = total
            sales_created += 1

        db.session.commit()
        click.echo(f"Seeded {sales_created} daily sales records for {len(product_by_item)} products.")

    @app.cli.command("train-stock-model")
    @with_appcontext
    def train_stock_model():
        """Train, evaluate, and tune the stock demand prediction model."""
        from app.ml.train import train_and_evaluate
        from app.services.forecast_service import ForecastService

        summary = train_and_evaluate()
        ForecastService.load_model(force_reload=True)
        best = summary["best_metrics"]
        click.echo(
            f"Best model: {summary['best_model']} | "
            f"MAE={best['mae']} RMSE={best['rmse']} R2={best['r2']}"
        )

    @app.cli.command("ml-eda")
    @with_appcontext
    def ml_eda():
        """Generate EDA summary statistics and charts in reports/figures/."""
        from app.ml.eda import run_eda

        stats = run_eda()
        click.echo(
            f"EDA complete: {stats['row_count']} rows ({stats['date_start']} to {stats['date_end']}), "
            f"mean={stats['mean_daily_sales']}"
        )
