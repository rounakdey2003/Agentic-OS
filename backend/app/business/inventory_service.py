from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from app.models.business import Inventory, InventoryMovement, Product, Warehouse


class InsufficientStockError(ValueError):
    """Raised when attempting to allocate or reserve more stock than available."""


def find_warehouse_by_location(db: Session, organization_id: str, location_hint: str | None) -> Warehouse | None:
    query = db.query(Warehouse).filter(
        Warehouse.organization_id == organization_id,
        Warehouse.deleted_at.is_(None),
        Warehouse.status == "active",
    )
    warehouses = query.all()
    if not warehouses:
        return None
    if location_hint:
        hint = location_hint.lower()
        for wh in warehouses:
            if hint in wh.city.lower() or hint in wh.name.lower() or hint in wh.code.lower():
                return wh
    return warehouses[0]


def check_stock_availability(
    db: Session,
    organization_id: str,
    warehouse_id: str,
    required_units: int,
    product_id: str | None = None,
) -> dict[str, Any]:
    q = (
        db.query(Inventory, Product)
        .join(Product, Inventory.product_id == Product.id)
        .filter(
            Inventory.organization_id == organization_id,
            Inventory.warehouse_id == warehouse_id,
            Product.deleted_at.is_(None),
        )
    )
    if product_id:
        q = q.filter(Inventory.product_id == product_id)

    rows = q.all()
    items = []
    total_available = 0
    low_stock_items = []
    for inv, prod in rows:
        avail = inv.quantity_available
        total_available += avail
        item_info = {
            "inventory_id": inv.id,
            "product_id": prod.id,
            "sku": prod.sku,
            "product_name": prod.name,
            "unit_price": prod.unit_price,
            "unit_weight_kg": prod.unit_weight_kg,
            "on_hand": inv.quantity_on_hand,
            "reserved": inv.quantity_reserved,
            "available": avail,
            "min_stock_level": inv.min_stock_level,
            "is_low_stock": avail < inv.min_stock_level,
        }
        items.append(item_info)
        if avail < inv.min_stock_level:
            low_stock_items.append(item_info)

    # Sort descending by available stock so allocation picks well-stocked SKUs first
    items.sort(key=lambda x: x["available"], reverse=True)
    return {
        "warehouse_id": warehouse_id,
        "required_units": required_units,
        "total_available": total_available,
        "sufficient": total_available >= required_units,
        "shortfall": max(0, required_units - total_available),
        "items": items,
        "low_stock_items": low_stock_items,
    }


def reserve_inventory_units(
    db: Session,
    organization_id: str,
    warehouse_id: str,
    product_id: str,
    quantity: int,
    workflow_id: str | None = None,
    notes: str = "Workflow stock reservation",
) -> Inventory:
    if quantity <= 0:
        raise ValueError("Reservation quantity must be positive.")

    inv = (
        db.query(Inventory)
        .filter(
            Inventory.organization_id == organization_id,
            Inventory.warehouse_id == warehouse_id,
            Inventory.product_id == product_id,
        )
        .first()
    )
    if not inv:
        raise InsufficientStockError("Inventory record not found for warehouse and product.")

    if inv.quantity_available < quantity:
        raise InsufficientStockError(
            f"Insufficient available stock: requested {quantity}, available {inv.quantity_available}."
        )

    inv.quantity_reserved += quantity
    db.add(
        InventoryMovement(
            organization_id=organization_id,
            inventory_id=inv.id,
            warehouse_id=warehouse_id,
            product_id=product_id,
            movement_type="reserve",
            quantity=quantity,
            reference_type="workflow" if workflow_id else "manual",
            reference_id=workflow_id,
            notes=notes,
        )
    )
    db.flush()
    return inv


def release_inventory_reservation(
    db: Session,
    organization_id: str,
    warehouse_id: str,
    product_id: str,
    quantity: int,
    workflow_id: str | None = None,
    notes: str = "Compensation release of reserved stock",
) -> Inventory | None:
    inv = (
        db.query(Inventory)
        .filter(
            Inventory.organization_id == organization_id,
            Inventory.warehouse_id == warehouse_id,
            Inventory.product_id == product_id,
        )
        .first()
    )
    if not inv:
        return None
    release_qty = min(quantity, inv.quantity_reserved)
    if release_qty <= 0:
        return inv
    inv.quantity_reserved -= release_qty
    db.add(
        InventoryMovement(
            organization_id=organization_id,
            inventory_id=inv.id,
            warehouse_id=warehouse_id,
            product_id=product_id,
            movement_type="release",
            quantity=release_qty,
            reference_type="compensation",
            reference_id=workflow_id,
            notes=notes,
        )
    )
    db.flush()
    return inv


def adjust_inventory(
    db: Session,
    organization_id: str,
    inventory_id: str,
    delta: int,
    notes: str = "Manual inventory adjustment",
) -> Inventory:
    inv = (
        db.query(Inventory)
        .filter(Inventory.id == inventory_id, Inventory.organization_id == organization_id)
        .first()
    )
    if not inv:
        raise ValueError("Inventory item not found.")
    new_on_hand = inv.quantity_on_hand + delta
    if new_on_hand < inv.quantity_reserved:
        raise InsufficientStockError("Cannot reduce on-hand stock below currently reserved units.")
    inv.quantity_on_hand = new_on_hand
    db.add(
        InventoryMovement(
            organization_id=organization_id,
            inventory_id=inv.id,
            warehouse_id=inv.warehouse_id,
            product_id=inv.product_id,
            movement_type="adjustment",
            quantity=abs(delta),
            reference_type="manual",
            notes=f"{notes} ({'+' if delta >= 0 else ''}{delta})",
        )
    )
    db.flush()
    return inv

