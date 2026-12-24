from ..schemas import Carton
from .models import Finding


def carton_exclusion(carton: Carton) -> Finding | None:
    if carton.approval == "rejected":
        return Finding("carton_rejected", f"{carton.sku} is rejected.", carton.sku)
    if carton.kind == "recovered" and (carton.approval != "approved" or carton.inspection != "passed"):
        return Finding(
            "recovered_not_approved",
            f"{carton.sku} needs a passed inspection and approval. Current status is "
            f"{carton.inspection} / {carton.approval}.",
            carton.sku,
        )
    if carton.inspection == "failed":
        return Finding("carton_inspection_failed", f"{carton.sku} failed inspection.", carton.sku)
    if carton.stock == 0:
        return Finding("no_stock", f"{carton.sku} has zero available stock.", carton.sku)
    return None
