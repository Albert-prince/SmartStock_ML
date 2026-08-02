from app import db
from app.models import Product, StockMovement


class InventoryError(ValueError):
    pass


class InventoryService:
    @staticmethod
    def adjust_stock(product: Product, quantity_change: int, reason: str):
        new_quantity = product.quantity + quantity_change
        if new_quantity < 0:
            raise InventoryError("Stock cannot fall below zero.")

        product.quantity = new_quantity
        movement = StockMovement(
            product=product,
            movement_type="IN" if quantity_change > 0 else "OUT",
            quantity=abs(quantity_change),
            reason=reason.strip() or "Manual adjustment",
        )
        db.session.add(movement)
        return movement
