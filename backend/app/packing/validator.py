from collections import Counter
from dataclasses import dataclass
from typing import Callable

from .eligibility import carton_exclusion
from .models import Axes, Finding, Item, Layout, PackedCarton, PackingInput, Placement, ValidationResult


@dataclass(frozen=True, slots=True)
class _Measured:
    item: Item
    low: Axes
    high: Axes


def _integers(values: Axes) -> bool:
    return isinstance(values, tuple) and len(values) == 3 and all(type(value) is int for value in values)


def _measure(placement: Placement, item: Item, report: Callable[[str, str, str | None], None]) -> _Measured | None:
    product = item.product
    item_id = item.instance_id
    if placement.product_sku != product.sku or type(placement.mass_g) is not int or placement.mass_g != product.mass_g:
        report("item_metadata", "Product SKU or mass differs from the order input.", item_id)
    if (
        not _integers(placement.original_dimensions_mm)
        or placement.original_dimensions_mm != item.dimensions_mm
    ):
        report("original_dimensions", "Original dimensions differ from the product dimensions.", item_id)
    if placement.rotation not in product.rotations:
        report("rotation_forbidden", f"Rotation {placement.rotation} is forbidden for {product.sku}.", item_id)
        return None

    # Rebuild the physical geometry from the axis code and catalogue, independently of the engine's boxes.
    original = dict(zip("LWH", item.dimensions_mm, strict=True))
    a, b, c = placement.rotation
    expected_oriented = (original[a], original[b], original[c])
    if not _integers(placement.oriented_dimensions_mm) or placement.oriented_dimensions_mm != expected_oriented:
        report("oriented_dimensions", "Oriented dimensions do not match the selected allowed rotation.", item_id)
    pad = product.clearance_mm
    x, y, z = expected_oriented
    expected_envelope = (x + 2 * pad, y + 2 * pad, z + 2 * pad)
    if (
        type(placement.clearance_mm) is not int or placement.clearance_mm != pad
        or not _integers(placement.envelope_dimensions_mm) or placement.envelope_dimensions_mm != expected_envelope
    ):
        report("clearance_geometry", "The envelope must include the required clearance on all six faces.", item_id)
    low = placement.envelope_origin_mm
    if not _integers(low) or min(low) < 0:
        report("coordinates", "Envelope coordinates must be three nonnegative integer millimetres.", item_id)
        return None
    x, y, z = low
    expected_origin = (x + pad, y + pad, z + pad)
    if not _integers(placement.product_origin_mm) or placement.product_origin_mm != expected_origin:
        report("product_origin", "Product origin does not match the envelope origin and clearance.", item_id)
    length, width, height = expected_envelope
    return _Measured(item, low, (x + length, y + width, z + height))


def _validate_carton(
    packed: PackedCarton, inputs: PackingInput, expected: dict[str, Item], seen: Counter[str],
    issues: list[Finding],
) -> None:
    def report(code: str, message: str, item_id: str | None = None) -> None:
        issues.append(Finding(code, message, packed.carton.sku, packed.instance_id, item_id))

    carton = next((entry for entry in inputs.cartons if entry.sku == packed.carton.sku), None)
    if carton is None:
        report("unknown_carton", "This carton SKU is absent from the inventory input.")
        return
    if carton != packed.carton:
        report("carton_metadata", "The carton snapshot differs from authoritative catalogue data.")

    if not packed.placements:
        report("empty_carton", "A used carton must contain an item.")

    limits = (carton.internal_length_mm, carton.internal_width_mm, carton.internal_height_mm)
    measured: dict[str, _Measured] = {}
    supports: dict[str, str] = {}
    payload = 0
    for placement in packed.placements:
        item_id = placement.item_id
        seen[item_id] += 1
        item = expected.get(item_id)
        if item is None:
            report("unknown_item", "This item instance is absent from the order.", item_id)
            continue
        payload += item.product.mass_g
        if seen[item_id] > 1:
            report("duplicate_item", "This item instance is assigned more than once.", item_id)
        shape = _measure(placement, item, report)
        if shape is None:
            continue

        if any(high > limit for high, limit in zip(shape.high, limits, strict=True)):
            report("bounds", "The padded envelope extends beyond the carton interior.", item_id)
        for other in measured.values():
            separated = any(
                max(shape.low[axis], other.low[axis]) >= min(shape.high[axis], other.high[axis])
                for axis in range(3)
            )
            if not separated:
                report("overlap", f"Padded envelopes overlap with {other.item.instance_id}.", item_id)

        if shape.low[2] == 0:
            if placement.supported_by is not None:
                report("floor_support", "A floor-standing item must have no item support reference.", item_id)
        else:
            base = measured.get(placement.supported_by)
            if base is None:
                report("unsupported", "An elevated item requires a supporting item earlier in the same carton.", item_id)
            elif shape.low[2] != base.high[2] or any(
                shape.low[axis] < base.low[axis] or shape.high[axis] > base.high[axis] for axis in (0, 1)
            ):
                report("unsupported", "The elevated item must make full contact with one base and cannot overhang.", item_id)
            else:
                supports[item_id] = base.item.instance_id
                base_product = base.item.product
                if item.product.clearance_mm or base_product.clearance_mm:
                    report("padded_stack", "A padded item cannot carry or rest on another item in this model.", item_id)
                if base_product.fragile:
                    report("fragile_support", "A fragile item cannot serve as a base.", item_id)
                if not base_product.stackable:
                    report("nonstackable_support", "The supporting item is marked non-stackable.", item_id)

        measured.setdefault(item_id, shape)

    if payload > carton.max_payload_g:
        report("payload", f"Assigned product mass {payload} g exceeds the payload limit of {carton.max_payload_g} g.")

    # Fold the support graph from the last item back to the floor to check cumulative descendant loads.
    loads: Counter[str] = Counter()
    for item_id, shape in reversed(measured.items()):
        supported_mass = loads[item_id]
        rating = shape.item.product.max_top_load_g
        if supported_mass and rating is None:
            report("unknown_top_load", "The supporting item has no known top-load rating.", item_id)
        elif rating is not None and supported_mass > rating:
            report("top_load", f"Cumulative supported mass {supported_mass} g exceeds the rating of {rating} g.", item_id)
        if item_id in supports:
            loads[supports[item_id]] += shape.item.product.mass_g + supported_mass


def validate_candidate(inputs: PackingInput, layout: Layout) -> ValidationResult:
    issues: list[Finding] = []
    warnings: list[Finding] = []
    if layout.order_id != inputs.order_id:
        issues.append(Finding("wrong_order", "The candidate identifies a different order."))
    if not layout.cartons:
        issues.append(Finding("no_cartons", "The candidate contains no cartons."))
    expected = {item.instance_id: item for item in inputs.items}
    observed: Counter[str] = Counter()
    quantity_by_sku = Counter(packed.carton.sku for packed in layout.cartons)
    if len({packed.instance_id for packed in layout.cartons}) != len(layout.cartons) or any(
        not packed.instance_id for packed in layout.cartons
    ):
        issues.append(Finding("carton_instance_identity", "Carton instance identifiers must be unique and nonempty."))

    for carton in inputs.cartons:
        quantity = quantity_by_sku[carton.sku]
        if not quantity:
            continue
        exclusion = carton_exclusion(carton)
        if exclusion:
            issues.append(exclusion)
        if carton.individual_asset and quantity > 1:
            issues.append(Finding("duplicate_asset", "This individual recovered asset is assigned more than once.", carton.sku))
        if quantity > carton.stock:
            issues.append(Finding("stock", f"{quantity} cartons requested with {carton.stock} in stock.", carton.sku))
        if carton.compatibility_notes:
            warnings.append(Finding(
                "manual_carton_review", f"Review carton {carton.sku} compatibility: {carton.compatibility_notes}", carton.sku,
            ))

    for packed in layout.cartons:
        _validate_carton(packed, inputs, expected, observed, issues)
    for item_id in expected:
        if item_id not in observed:
            issues.append(Finding("missing_item", "This order item has no placement.", item_id=item_id))

    reviewed_products = set()
    for item in inputs.items:
        product = item.product
        if observed[item.instance_id] and product.handling_notes and product.sku not in reviewed_products:
            warnings.append(Finding(
                "manual_product_review", f"Review product {product.sku} handling: {product.handling_notes}",
                item_id=item.instance_id,
            ))
            reviewed_products.add(product.sku)
    return ValidationResult(not issues, tuple(issues), bool(warnings), tuple(warnings))
