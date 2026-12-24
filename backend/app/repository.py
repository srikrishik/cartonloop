import json
import sqlite3
from enum import StrEnum

from .errors import DataError, Issue
from .schemas import Carton, Order, OrderLine, Product


class Resource(StrEnum):
    PRODUCTS = "products"
    CARTONS = "cartons"
    ORDERS = "orders"

    @property
    def model(self):
        return MODELS[self]

    @property
    def identifier(self) -> str:
        return "order_id" if self == Resource.ORDERS else "sku"


MODELS = {Resource.PRODUCTS: Product, Resource.CARTONS: Carton, Resource.ORDERS: Order}


def _catalogue_model(resource: Resource, row: sqlite3.Row) -> Product | Carton:
    values = dict(row)
    if resource == Resource.PRODUCTS:
        values["rotations"] = json.loads(values["rotations"])
        values["fragile"] = bool(values["fragile"])
        values["stackable"] = bool(values["stackable"])
    else:
        values["individual_asset"] = bool(values["individual_asset"])
    return resource.model.model_validate(values)


def _orders(connection: sqlite3.Connection, order_id: str | None = None) -> list[Order]:
    query = """
        SELECT o.order_id, l.product_sku, l.quantity
        FROM orders AS o LEFT JOIN order_lines AS l USING (order_id)
    """
    parameters = ()
    if order_id is not None:
        query += " WHERE o.order_id = ?"
        parameters = (order_id,)
    grouped: dict[str, list[OrderLine]] = {}
    for row in connection.execute(query + " ORDER BY o.order_id, l.position", parameters):
        grouped.setdefault(row["order_id"], []).append(
            OrderLine(product_sku=row["product_sku"], quantity=row["quantity"])
        )
    return [Order(order_id=identifier, lines=lines) for identifier, lines in grouped.items()]


def find(connection: sqlite3.Connection, resource: Resource, identifier: str):
    if resource == Resource.ORDERS:
        return next(iter(_orders(connection, identifier)), None)
    row = connection.execute(f"SELECT * FROM {resource} WHERE sku = ?", (identifier,)).fetchone()
    return _catalogue_model(resource, row) if row else None


def list_records(connection: sqlite3.Connection, resource: Resource):
    if resource == Resource.ORDERS:
        return _orders(connection)
    return [
        _catalogue_model(resource, row)
        for row in connection.execute(f"SELECT * FROM {resource} ORDER BY sku")
    ]


def require(connection: sqlite3.Connection, resource: Resource, identifier: str):
    record = find(connection, resource, identifier)
    if record is None:
        raise DataError(404, Issue(field=resource.identifier, message=f"{identifier} was not found."))
    return record


def check_order_references(
    connection: sqlite3.Connection, order: Order, rows: tuple[int, ...] = ()
) -> list[Issue]:
    issues = []
    for index, line in enumerate(order.lines):
        if connection.execute("SELECT 1 FROM products WHERE sku = ?", (line.product_sku,)).fetchone() is None:
            issues.append(Issue(
                field="product_sku" if rows else f"lines.{index}.product_sku",
                row=rows[index] if rows else None,
                message=f"Unknown product SKU {line.product_sku}.",
            ))
    return issues


def save(
    connection: sqlite3.Connection, resource: Resource, record: Product | Carton | Order,
    *, update: bool = False,
):
    identifier = getattr(record, resource.identifier)
    previous = find(connection, resource, identifier)
    if update and previous is None:
        raise DataError(404, Issue(field=resource.identifier, message=f"{identifier} was not found."))
    if not update and previous is not None:
        raise DataError(409, Issue(field=resource.identifier, message=f"{identifier} already exists."))

    if isinstance(record, Order):
        issues = check_order_references(connection, record)
        if issues:
            raise DataError(422, *issues)
        if update:
            connection.execute("DELETE FROM order_lines WHERE order_id = ?", (identifier,))
        else:
            connection.execute("INSERT INTO orders (order_id) VALUES (?)", (identifier,))
        connection.executemany(
            "INSERT INTO order_lines (order_id, product_sku, quantity, position) VALUES (?, ?, ?, ?)",
            [(identifier, line.product_sku, line.quantity, index) for index, line in enumerate(record.lines)],
        )
    else:
        values = record.model_dump(exclude={"sku"})
        if isinstance(record, Product):
            values["rotations"] = json.dumps(values["rotations"])
        columns = ", ".join(values)
        if update:
            assignments = ", ".join(f"{column} = ?" for column in values)
            connection.execute(f"UPDATE {resource} SET {assignments} WHERE sku = ?", (*values.values(), identifier))
        else:
            placeholders = ", ".join("?" for _ in values)
            connection.execute(
                f"INSERT INTO {resource} (sku, {columns}) VALUES (?, {placeholders})",
                (identifier, *values.values()),
            )
    return record


def delete(connection: sqlite3.Connection, resource: Resource, identifier: str) -> None:
    if resource == Resource.PRODUCTS and connection.execute(
        "SELECT 1 FROM order_lines WHERE product_sku = ? LIMIT 1", (identifier,)
    ).fetchone():
        raise DataError(409, Issue(field="sku", message="This product is used on an order and cannot be deleted."))
    result = connection.execute(f"DELETE FROM {resource} WHERE {resource.identifier} = ?", (identifier,))
    if not result.rowcount:
        raise DataError(404, Issue(field=resource.identifier, message=f"{identifier} was not found."))
