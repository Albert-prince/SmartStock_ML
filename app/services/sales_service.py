from datetime import datetime
from decimal import Decimal

from app import db
from app.models import Product, Sale, SaleItem, StockMovement


class SaleError(ValueError):
    pass


class SalesService:
    @staticmethod
    def create_sale(user_id: int, payment_method: str, requested_items: list[dict]):
        normalized = []
        total = Decimal("0.00")

        for requested in requested_items:
            product = db.session.get(Product, int(requested["product_id"]))
            quantity = int(requested["quantity"])

            if not product:
                raise SaleError("A selected product no longer exists.")
            if quantity <= 0:
                raise SaleError("Sale quantities must be greater than zero.")
            if product.quantity < quantity:
                raise SaleError(
                    f"Insufficient stock for {product.name}. Available: {product.quantity}."
                )

            unit_price = Decimal(product.selling_price)
            subtotal = unit_price * quantity
            total += subtotal
            normalized.append((product, quantity, unit_price, subtotal))

        if not normalized:
            raise SaleError("Select at least one product.")

        receipt_number = f"SS-{datetime.utcnow():%Y%m%d%H%M%S%f}"
        sale = Sale(
            receipt_number=receipt_number,
            total=total,
            payment_method=payment_method,
            user_id=user_id,
        )
        db.session.add(sale)
        db.session.flush()

        for product, quantity, unit_price, subtotal in normalized:
            product.quantity -= quantity
            db.session.add(
                SaleItem(
                    sale=sale,
                    product=product,
                    quantity=quantity,
                    unit_price=unit_price,
                    subtotal=subtotal,
                )
            )
            db.session.add(
                StockMovement(
                    product=product,
                    movement_type="OUT",
                    quantity=quantity,
                    reason=f"Sale {receipt_number}",
                )
            )

        db.session.commit()
        return sale
