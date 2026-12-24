from .allocation import Selection
from .models import Comparison, MaterialBasis, Plan, PlanMetrics, Snapshot, Totals


def summarize(selection: Selection) -> Totals:
    rows = [candidate.metrics for candidate in selection.values()]
    internal = sum(row.internal_volume_mm3 for row in rows)
    occupied = sum(row.occupied_product_volume_mm3 for row in rows)
    void = sum(row.unoccupied_product_volume_mm3 for row in rows)
    material = [row.known_new_carton_material_mass_g for row in rows]
    return Totals(
        packaging_cost_minor=sum(row.declared_packaging_cost_minor for row in rows),
        carton_unit_cost_minor=sum(row.carton_unit_cost_total_minor for row in rows),
        preparation_cost_minor=sum(row.preparation_cost_total_minor for row in rows),
        cartons=sum(row.carton_count for row in rows),
        new_cartons=sum(row.new_carton_count for row in rows),
        recovered_cartons=sum(row.recovered_carton_count for row in rows),
        internal_volume_mm3=internal, occupied_product_volume_mm3=occupied, void_volume_mm3=void,
        utilization_percent=round(100 * occupied / internal, 4) if internal else None,
        void_percent=round(100 * void / internal, 4) if internal else None,
        known_new_material_mass_g=None if None in material else sum(value for value in material if value is not None),
    )


def plan_metrics(snapshot: Snapshot, selection: Selection, basis: MaterialBasis) -> PlanMetrics:
    items = {order.order_id: sum(line.quantity for line in order.lines) for order in snapshot.orders}
    requested = sum(items.values())
    assigned = sum(items[order_id] for order_id in selection)
    totals = summarize(selection)
    indicator = totals.new_cartons if basis == "new_carton_count_proxy" else totals.known_new_material_mass_g
    return PlanMetrics(
        requested_orders=len(items), assigned_orders=len(selection), unassigned_orders=len(items) - len(selection),
        requested_items=requested, assigned_items=assigned, unassigned_items=requested - assigned,
        coverage_percent=round(100 * len(selection) / len(items), 4), totals=totals, material_indicator_value=indicator,
        independent_validator_violations=0, aggregate_inventory_violations=0,
    )


def compare_plans(reference_plan: Plan, reference: Selection, result: Selection) -> Comparison:
    matched = tuple(sorted(reference.keys() & result.keys()))
    before = summarize({order_id: reference[order_id] for order_id in matched}) if matched else None
    after = summarize({order_id: result[order_id] for order_id in matched}) if matched else None
    old_mass = before.known_new_material_mass_g if before else None
    new_mass = after.known_new_material_mass_g if after else None
    return Comparison(
        reference_strategy=reference_plan.strategy, reference_assigned_orders=len(reference), result_assigned_orders=len(result),
        coverage_delta_orders=len(result) - len(reference),
        coverage_delta_points=round(100 * (len(result) - len(reference)) / reference_plan.metrics.requested_orders, 4),
        matched_order_ids=matched, matched_reference=before, matched_result=after,
        matched_cost_savings_minor=(before.packaging_cost_minor - after.packaging_cost_minor) if matched else None,
        matched_void_delta_mm3=(after.void_volume_mm3 - before.void_volume_mm3) if matched else None,
        matched_new_carton_delta=(after.new_cartons - before.new_cartons) if matched else None,
        matched_recovered_carton_delta=(after.recovered_cartons - before.recovered_cartons) if matched else None,
        matched_known_new_mass_delta_g=new_mass - old_mass if new_mass is not None and old_mass is not None else None,
    )
