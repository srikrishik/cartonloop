from collections import Counter

from .allocation import Allocation, Selection, availability, candidate_key, shortfalls
from .models import Assignment, InventoryUse, OrderPool, Plan, Pool, Snapshot
from .objectives import Objective


def describe_plan(
    snapshot: Snapshot, pool: Pool, allocation: Allocation, objective: Objective,
) -> tuple[tuple[Assignment, ...], tuple[InventoryUse, ...]]:
    selected = allocation.selection or {}
    remaining = availability(snapshot.cartons)
    consumption: Counter[str] = Counter()
    users: dict[str, list[str]] = {}
    for order_id, choice in selected.items():
        for use in choice.carton_usage:
            consumption[use.sku] += use.quantity
            remaining[use.sku] -= use.quantity
            users.setdefault(use.sku, []).append(order_id)
    cartons = {carton.sku: carton for carton in snapshot.cartons}
    usage = tuple(
        InventoryUse(sku, cartons[sku].stock, quantity, remaining[sku], cartons[sku].individual_asset)
        for sku, quantity in sorted(consumption.items())
    )

    assignments = []
    for entry in pool.orders:
        choice = selected.get(entry.order_id)
        if choice is None:
            assignments.append(_unassigned(entry, allocation, remaining))
            continue
        available_for_order = remaining.copy()
        for use in choice.carton_usage:
            available_for_order[use.sku] += use.quantity
        reasons = list(choice.explanations)
        metrics = choice.metrics
        if objective.definition.material_basis == "new_carton_count_proxy":
            material = f"{metrics.new_carton_count} new carton(s) as the material proxy"
        else:
            material = f"{metrics.known_new_carton_material_mass_g} g of known new carton material"
        reasons.append(
            f"This layout uses {metrics.declared_packaging_cost_minor} paise in declared costs, "
            f"{material}, and {metrics.unoccupied_product_volume_mm3} mm³ unoccupied volume."
        )
        if allocation.strategy == "global":
            reasons.append("Selected in the fulfillment-first batch allocation over the saved candidate pool.")
        elif allocation.strategy == "conventional":
            reasons.append("Selected in order sequence using the suitable all-new preference and compact-fit ranking.")
        else:
            reasons.append("Selected as the lowest-scoring candidate available when this order was reached.")

        recovered = [use.sku for use in choice.carton_usage if cartons[use.sku].kind == "recovered"]
        for sku in recovered:
            contenders = [
                other.order_id for other in pool.orders if other.order_id != entry.order_id
                and any(sku in {use.sku for use in option.carton_usage} for option in other.candidates)
            ]
            if contenders:
                reasons.append(
                    f"Recovered carton {sku} is allocated to this order in this plan. "
                    f"Other retained layouts also use it for {', '.join(contenders)}."
                )

        alternatives = [
            option for option in entry.candidates if option.carton_usage != choice.carton_usage
        ]
        blocked = ()
        if alternatives:
            best = min(alternatives, key=lambda option: candidate_key(option, allocation.strategy, objective))
            blocked = shortfalls(best, available_for_order)
            if blocked:
                for sku in blocked:
                    other_users = [order for order in users.get(sku, []) if order != entry.order_id]
                    reasons.append(
                        f"An alternative layout lacks {sku} in the final stock balance."
                        + (f" This plan uses it for {', '.join(sorted(other_users))}." if other_users else "")
                    )
            elif candidate_key(best, allocation.strategy, objective) < candidate_key(choice, allocation.strategy, objective):
                reasons.append("Another retained stock pattern ranks ahead for this order on its own. "
                               "The reported result is the selection produced by the stated strategy and solver status.")
            else:
                reasons.append("The selected carton usage ranked ahead of the best alternative stock pattern under this strategy.")
        else:
            reasons.append("This order has one retained carton usage pattern in the candidate pool.")

        assignments.append(Assignment(
            entry.order_id, choice.candidate_id, choice.carton_usage, "assigned", tuple(reasons), blocked,
            choice.validation.manual_review_required, choice.validation.warnings,
        ))
    return tuple(assignments), usage


def _unassigned(entry: OrderPool, allocation: Allocation, remaining: dict[str, int]) -> Assignment:
    if not entry.candidates:
        details = ["The bounded packing search produced no eligible validated candidate for this order."]
        relevant = [finding.message for finding in entry.diagnostics if finding.code != "heuristic_no_candidate"]
        details.extend(relevant[:4])
        if entry.truncation_reasons:
            details.append("Search limits applied: " + ", ".join(entry.truncation_reasons) + ".")
        return Assignment(entry.order_id, None, (), "no_candidate_found", tuple(details))
    if allocation.selection is None:
        return Assignment(
            entry.order_id, None, (), "solver_no_incumbent",
            ("The first solver stage returned no feasible incumbent within its reported status and budget.",),
        )
    unavailable = [shortfalls(choice, remaining) for choice in entry.candidates]
    if all(unavailable):
        blocked = tuple(sorted({sku for missing in unavailable for sku in missing}))
        return Assignment(
            entry.order_id, None, (), "stock_conflict",
            ("Every retained candidate needs stock unavailable in this plan's remaining inventory.",), blocked,
        )
    return Assignment(
        entry.order_id, None, (), "unassigned_in_incumbent",
        ("A retained candidate fits the final stock balance. The returned allocation did not establish maximum fulfillment.",),
    )


def selection_from_plan(plan: Plan, pool: Pool) -> Selection:
    by_id = {candidate.candidate_id: candidate for order in pool.orders for candidate in order.candidates}
    return {
        assignment.order_id: by_id[assignment.candidate_id]
        for assignment in plan.assignments if assignment.candidate_id is not None
    }
