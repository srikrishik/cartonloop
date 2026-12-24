from collections import Counter

from ..packing.metrics import measure_candidate
from ..packing.models import Finding, PackingInput
from ..packing.validator import validate_candidate
from .allocation import Selection
from .models import Pool, Snapshot


def validate_plan(
    snapshot: Snapshot, inputs: dict[str, PackingInput], pool: Pool, selected: Selection,
) -> tuple[tuple[Finding, ...], tuple[Finding, ...]]:
    geometry = []
    inventory = []
    authorized = {
        entry.order_id: {candidate.candidate_id: candidate for candidate in entry.candidates}
        for entry in pool.orders
    }
    consumption: Counter[str] = Counter()
    for order_id, candidate in selected.items():
        expected = inputs.get(order_id)
        if expected is None:
            geometry.append(Finding("unknown_order", f"Selected order {order_id} is absent from the snapshot."))
            continue
        for box in candidate.layout.cartons:
            consumption[box.carton.sku] += 1
        actual = validate_candidate(expected, candidate.layout)
        geometry.extend(actual.issues)
        if authorized.get(order_id, {}).get(candidate.candidate_id) != candidate:
            geometry.append(Finding("candidate_pool", f"Selection for {order_id} differs from the validated pool."))
        if actual.valid and measure_candidate(expected, candidate.layout) != (candidate.carton_usage, candidate.metrics):
            geometry.append(Finding("candidate_totals", f"Usage or metrics differ from the layout for {order_id}."))
    by_sku = {carton.sku: carton for carton in snapshot.cartons}
    for sku, required in sorted(consumption.items()):
        carton = by_sku.get(sku)
        if carton is None or required > carton.stock:
            available = carton.stock if carton else 0
            inventory.append(Finding("aggregate_stock", f"{sku} uses {required} cartons with {available} available.", sku))
        if carton and carton.individual_asset and required > 1:
            inventory.append(Finding("aggregate_asset", f"Individual recovered asset {sku} was allocated more than once.", sku))
    return tuple(geometry), tuple(inventory)
