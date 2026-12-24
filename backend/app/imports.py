import csv
import io
import re
from dataclasses import dataclass

from pydantic import ValidationError

from .errors import DataError, Issue, validation_issues
from .repository import Resource, check_order_references, find, save
from .schemas import Carton, ImportResult, Order, OrderLine, Product

MAX_CSV_BYTES = 1024 * 1024
MAX_ROWS = 1000
MAX_ERRORS = 50
NUMBERS = {
    "length_mm", "width_mm", "height_mm", "mass_g", "clearance_mm", "max_top_load_g",
    "internal_length_mm", "internal_width_mm", "internal_height_mm",
    "external_length_mm", "external_width_mm", "external_height_mm", "tare_g",
    "max_payload_g", "material_mass_g", "unit_cost_minor", "preparation_cost_minor",
    "stock", "quantity",
}
BOOLEANS = {"fragile", "stackable", "individual_asset"}
ORDER_COLUMNS = {"order_id", "product_sku", "quantity"}


@dataclass
class CsvRecord:
    record: Product | Carton | Order
    rows: tuple[int, ...]


def _convert(field: str, value: str):
    if field in NUMBERS:
        if not re.fullmatch(r"-?[0-9]{1,10}", value):
            raise ValueError("Enter a whole number with at most ten digits.")
        return int(value)
    if field in BOOLEANS:
        if value.lower() not in {"true", "false"}:
            raise ValueError("Enter true or false.")
        return value.lower() == "true"
    if field == "rotations":
        return [part.strip() for part in value.split("|")]
    return value


def parse_csv(resource: Resource, content: bytes) -> tuple[list[CsvRecord], int]:
    if len(content) > MAX_CSV_BYTES:
        raise DataError(413, Issue(field="file", message="Maximum CSV size is 1 MiB."))
    try:
        reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    except UnicodeDecodeError as error:
        raise DataError(422, Issue(field="file", message="Use a UTF-8 encoded CSV.")) from error

    model = resource.model
    required = ORDER_COLUMNS if resource == Resource.ORDERS else {
        field for field, definition in model.model_fields.items() if definition.is_required()
    }
    allowed = ORDER_COLUMNS if resource == Resource.ORDERS else set(model.model_fields)
    records = []
    orders: dict[str, dict[str, tuple[OrderLine, int]]] = {}
    seen = set()
    issues = []
    count = 0
    try:
        header = [field.strip() for field in next(reader, [])]
        issues.extend(Issue(row=1, field=field, message="Required column is missing.") for field in sorted(required - set(header)))
        issues.extend(Issue(row=1, field=field or "file", message="Unexpected column.") for field in sorted(set(header) - allowed))
        if len(set(header)) != len(header):
            issues.append(Issue(row=1, field="file", message="Column names must be unique."))
        if issues:
            raise DataError(422, *issues[:MAX_ERRORS])
        while True:
            row = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            count += 1
            if count > MAX_ROWS:
                raise DataError(413, Issue(field="file", row=row, message=f"Maximum is {MAX_ROWS} data rows."))
            if len(cells) != len(header):
                issues.append(Issue(row=row, field="file", message=f"Expected {len(header)} columns, found {len(cells)}."))
            else:
                values = {}
                conversion_errors = []
                for field, cell in zip(header, cells, strict=True):
                    value = cell.strip()
                    if not value and field not in required:
                        continue
                    try:
                        values[field] = _convert(field, value)
                    except ValueError as error:
                        conversion_errors.append(Issue(row=row, field=field, message=str(error)))
                if conversion_errors:
                    issues.extend(conversion_errors)
                else:
                    try:
                        if resource == Resource.ORDERS:
                            order = Order.model_validate({
                                "order_id": values["order_id"],
                                "lines": [{"product_sku": values["product_sku"], "quantity": values["quantity"]}],
                            })
                            line = order.lines[0]
                            lines = orders.setdefault(order.order_id, {})
                            if line.product_sku in lines:
                                issues.append(Issue(row=row, field="product_sku", message="Duplicate product for this order."))
                            else:
                                lines[line.product_sku] = (line, row)
                        else:
                            record = model.model_validate(values)
                            if record.sku in seen:
                                issues.append(Issue(row=row, field="sku", message="Duplicate SKU in this file."))
                            else:
                                seen.add(record.sku)
                                records.append(CsvRecord(record, (row,)))
                    except ValidationError as error:
                        for issue in validation_issues(error.errors(), row):
                            issue.field = issue.field.removeprefix("lines.0.")
                            issues.append(issue)
            if len(issues) >= MAX_ERRORS:
                break
    except csv.Error as error:
        raise DataError(422, Issue(row=reader.line_num or 1, field="file", message=f"Malformed CSV ({error}).")) from error

    if not count:
        issues.append(Issue(row=2, field="file", message="Provide at least one data row."))
    if issues:
        raise DataError(422, *issues[:MAX_ERRORS])
    for order_id, by_product in orders.items():
        lines, rows = zip(*by_product.values(), strict=True)
        records.append(CsvRecord(Order(order_id=order_id, lines=list(lines)), rows))
    return records, count


def apply_import(connection, resource: Resource, records: list[CsvRecord], *, keep_identical: bool = False) -> int:
    pending = []
    issues = []
    for entry in records:
        record = entry.record
        identifier = getattr(record, resource.identifier)
        existing = find(connection, resource, identifier)
        if keep_identical and existing == record:
            continue
        if existing is not None:
            issues.append(Issue(
                row=entry.rows[0], field=resource.identifier, message=f"{identifier} already exists.",
            ))
        if isinstance(record, Order):
            issues.extend(check_order_references(connection, record, entry.rows))
        pending.append(record)
    if issues:
        raise DataError(422, *issues[:MAX_ERRORS])
    for record in pending:
        save(connection, resource, record)
    return len(pending)


def import_csv(database, resource: Resource, content: bytes) -> ImportResult:
    records, count = parse_csv(resource, content)
    with database.connect(write=True) as connection:
        created = apply_import(connection, resource, records)
    return ImportResult(records_created=created, rows_imported=count)
