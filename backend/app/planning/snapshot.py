from dataclasses import replace
from typing import Sequence

from .. import repository
from ..database import Database
from ..errors import DataError, Issue
from ..packing.inputs import check_order_size, make_input
from ..packing.models import MAX_CATALOGUE_CARTONS, PackingInput
from ..repository import Resource
from .models import MAX_ORDERS, InventoryOverrideChange, Snapshot, StockOverride


def load_snapshot(database: Database, order_ids: Sequence[str]) -> Snapshot:
    if not 1 <= len(order_ids) <= MAX_ORDERS or len(order_ids) != len(set(order_ids)):
        raise DataError(422, Issue(field="order_ids", message=f"Provide 1–{MAX_ORDERS} distinct order identifiers."))
    with database.connect() as connection:
        connection.execute("BEGIN")
        orders = tuple(repository.require(connection, Resource.ORDERS, order_id) for order_id in sorted(order_ids))
        for order in orders:
            check_order_size(order)
        skus = sorted({line.product_sku for order in orders for line in order.lines})
        products = tuple(repository.require(connection, Resource.PRODUCTS, sku) for sku in skus)
        if connection.execute("SELECT COUNT(*) FROM cartons").fetchone()[0] > MAX_CATALOGUE_CARTONS:
            raise DataError(422, Issue(field="cartons", message=f"Planning supports up to {MAX_CATALOGUE_CARTONS} carton records."))
        cartons = tuple(repository.list_records(connection, Resource.CARTONS))
    return Snapshot(orders, products, cartons)


def packing_inputs(snapshot: Snapshot) -> dict[str, PackingInput]:
    products = {product.sku: product for product in snapshot.products}
    return {
        order.order_id: make_input(order, products, snapshot.cartons)
        for order in sorted(snapshot.orders, key=lambda order: order.order_id)
    }


def apply_overrides(snapshot: Snapshot, overrides: Sequence[StockOverride]) -> tuple[Snapshot, tuple[InventoryOverrideChange, ...]]:
    by_sku = {carton.sku: carton for carton in snapshot.cartons}
    updated = {}
    changes = []
    for entry in sorted(overrides, key=lambda entry: entry.sku):
        carton = by_sku.get(entry.sku)
        if carton is None:
            raise DataError(422, Issue(field="stock_overrides", message=f"Carton {entry.sku} is absent from the saved snapshot."))
        if entry.sku in updated or not 0 <= entry.stock <= carton.stock:
            raise DataError(422, Issue(
                field="stock_overrides",
                message=f"Provide one override for {entry.sku} between zero and its saved stock of {carton.stock}.",
            ))
        updated[entry.sku] = carton.model_copy(update={"stock": entry.stock})
        changes.append(InventoryOverrideChange(entry.sku, carton.stock, entry.stock))
    revised = replace(snapshot, cartons=tuple(updated.get(carton.sku, carton) for carton in snapshot.cartons))
    return revised, tuple(changes)
