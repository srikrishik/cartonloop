from ..schemas import Carton
from .geometry import fits_dimensions, inside_dimensions
from .models import Finding, Item, Layout, ValidationResult
from .orientations import AXIS_ORDER, allowed_orientations, oriented_dimensions, padded_dimensions


def individual_fit_issue(item: Item, carton: Carton) -> Finding | None:
    product = item.product
    if product.mass_g > carton.max_payload_g:
        return Finding(
            "item_payload",
            f"{product.sku} alone exceeds the payload of {carton.sku}.",
            carton.sku, item_id=item.instance_id,
        )
    bounds = inside_dimensions(carton)
    allowed = [dimensions for _, dimensions in allowed_orientations(item)]
    if any(fits_dimensions(padded_dimensions(dimensions, product.clearance_mm), bounds) for dimensions in allowed):
        return None
    if any(
        fits_dimensions(padded_dimensions(oriented_dimensions(item.dimensions_mm, rotation), product.clearance_mm), bounds)
        for rotation in AXIS_ORDER
    ):
        code, message = "rotation_forbidden", "A padded fit would require an orientation outside its allowed rotations."
    elif any(fits_dimensions(dimensions, bounds) for dimensions in allowed):
        code, message = "clearance", "The product can fit in an allowed rotation, but its required clearance cannot."
    else:
        code, message = "too_small", "The carton interior is too small for this product in any allowed rotation."
    return Finding(code, f"{product.sku} in {carton.sku}. {message}", carton.sku, item_id=item.instance_id)


def explain_candidate(layout: Layout, validation: ValidationResult) -> tuple[str, ...]:
    reasons = []
    for packed in layout.cartons:
        carton = packed.carton
        payload = sum(placement.mass_g for placement in packed.placements)
        if carton.kind == "recovered":
            source = " The recovered carton is inspected and approved."
        else:
            source = ""
        stacked = sum(placement.supported_by is not None for placement in packed.placements)
        support = (
            f" {stacked} elevated placement(s) use full single-base support with verified load ratings."
            if stacked else " Every item is on the carton floor."
        )
        reasons.append(
            f"{packed.instance_id} uses {carton.sku} for {len(packed.placements)} item(s). "
            f"Clearance envelopes fit within the carton and the {payload} g product mass is within "
            f"the {carton.max_payload_g} g payload limit.{source}{support}"
        )
    if validation.manual_review_required:
        reasons.append("Review the operator handling and compatibility notes before using this layout.")
    return tuple(reasons)
