from collections.abc import Mapping, Sequence

from .. import repository
from ..database import Database
from ..errors import DataError, Issue
from ..repository import Resource
from ..schemas import Carton, Order, Product
from .models import MAX_CATALOGUE_CARTONS, MAX_ITEMS, Item, PackingInput


def check_order_size(order: Order) -> None:
    if sum(line.quantity for line in order.lines) > MAX_ITEMS:
        raise DataError(422, Issue(field="order_id", message=f"Packing supports up to {MAX_ITEMS} physical items per order."))


def make_input(order: Order, products: Mapping[str, Product], cartons: Sequence[Carton]) -> PackingInput:
    check_order_size(order)
    if len(cartons) > MAX_CATALOGUE_CARTONS:
        raise DataError(422, Issue(
            field="cartons", message=f"Packing supports catalogues with up to {MAX_CATALOGUE_CARTONS} carton records.",
        ))
    items = []
    for line in sorted(order.lines, key=lambda entry: entry.product_sku):
        product = products.get(line.product_sku)
        if product is None or product.sku != line.product_sku:
            raise DataError(422, Issue(field="order_id", message=f"Product {line.product_sku} is missing from the order inputs."))
        items.extend(Item(f"{product.sku}:{number}", product) for number in range(1, line.quantity + 1))
    return PackingInput(order.order_id, tuple(items), tuple(sorted(cartons, key=lambda carton: carton.sku)))


def load_input(database: Database, order_id: str) -> PackingInput:
    with database.connect() as connection:
        # A single read transaction gives the order, products, and stock a consistent snapshot.
        connection.execute("BEGIN")
        order = repository.require(connection, Resource.ORDERS, order_id)
        check_order_size(order)
        carton_count = connection.execute("SELECT COUNT(*) FROM cartons").fetchone()[0]
        if carton_count > MAX_CATALOGUE_CARTONS:
            raise DataError(422, Issue(
                field="cartons", message=f"Packing supports catalogues with up to {MAX_CATALOGUE_CARTONS} carton records.",
            ))
        products = {
            line.product_sku: repository.require(connection, Resource.PRODUCTS, line.product_sku)
            for line in order.lines
        }
        cartons = repository.list_records(connection, Resource.CARTONS)
    return make_input(order, products, cartons)
