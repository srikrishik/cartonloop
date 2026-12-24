from dataclasses import replace

import pytest

from backend.app.errors import DataError
from backend.app.packing.models import PackConfig
from backend.app.planning import allocation, pool as pool_module, service
from backend.app.planning.allocation import Allocation, global_allocate
from backend.app.planning.explanations import selection_from_plan
from backend.app.planning.fixtures import _carton, _order, _product, contention_fixture, performance_fixture
from backend.app.planning.models import Snapshot, Stage
from backend.app.planning.objectives import objective_for
from backend.app.planning.pool import build_pool
from backend.app.planning.service import plan_snapshot
from backend.app.planning.snapshot import packing_inputs
from backend.app.planning.validation import validate_plan


def run(snapshot=None, mode="cost-first", kind="benchmark", time_ms=1000):
    return plan_snapshot(snapshot or contention_fixture(), mode, PackConfig(), time_ms, kind)


def plans_by_strategy(result):
    return {plan.strategy: plan for plan in result.plans}


def stock_pattern(plan):
    return {entry.order_id: {use.sku: use.quantity for use in entry.carton_usage} for entry in plan.assignments}


def test_hand_checkable_contention_fulfillment_beats_lower_cost_incomplete_plan():
    result = run()
    plans = plans_by_strategy(result)
    global_plan = plans["global"]
    assert stock_pattern(global_plan) == {"STOCK-01": {"NEW-SMALL": 1}, "STOCK-02": {"REC-ONLY": 1}}
    assert stock_pattern(plans["independent"]) == {"STOCK-01": {"REC-ONLY": 1}, "STOCK-02": {}}
    assert stock_pattern(plans["conventional"]) == stock_pattern(global_plan)
    assert global_plan.metrics.assigned_orders == global_plan.metrics.assigned_items == 2
    assert global_plan.metrics.totals.packaging_cost_minor == 1025
    assert plans["independent"].metrics.totals.packaging_cost_minor == 325
    assert global_plan.solver.fulfillment.objective_value == 2
    assert global_plan.solver.fulfillment.status == global_plan.solver.objective.status == "OPTIMAL"
    assert global_plan.solver.max_fulfillment_proven and global_plan.solver.objective_proven_at_coverage
    assert global_plan.solver.ortools_version
    assert plans["independent"].assignments[1].reason == "stock_conflict"
    assert plans["independent"].assignments[1].blocked_carton_skus == ("REC-ONLY",)
    assert global_plan.assignments[0].blocked_carton_skus == ("REC-ONLY",)
    assert any("STOCK-01" in text for text in global_plan.assignments[1].explanations)


def test_benchmark_compares_cost_and_material_only_on_common_order_ids():
    result = run()
    conventional, independent = result.comparisons
    assert conventional.coverage_delta_orders == 0
    assert conventional.matched_cost_savings_minor == 0
    assert conventional.matched_order_ids == ("STOCK-01", "STOCK-02")
    assert independent.coverage_delta_orders == 1
    assert independent.coverage_delta_points == 50
    assert independent.matched_order_ids == ("STOCK-01",)
    assert independent.matched_reference.packaging_cost_minor == 325
    assert independent.matched_result.packaging_cost_minor == 700
    assert independent.matched_cost_savings_minor == -375
    assert independent.matched_new_carton_delta == 1
    assert independent.matched_recovered_carton_delta == -1


def test_benchmark_generates_one_pool_for_same_sorted_order_sequence(monkeypatch):
    original = pool_module.generate_candidates
    calls = []

    def spy(inputs, config):
        calls.append(inputs.order_id)
        return original(inputs, config)

    monkeypatch.setattr(pool_module, "generate_candidates", spy)
    snapshot = contention_fixture()
    result = run(replace(snapshot, orders=tuple(reversed(snapshot.orders))))
    assert calls == ["STOCK-01", "STOCK-02"]
    admitted = {candidate.candidate_id for entry in result.pool.orders for candidate in entry.candidates}
    for plan in result.plans:
        assert plan.candidate_count == len(admitted)
        assert plan.candidate_generation_ms == result.pool.generation_ms
        assert [entry.order_id for entry in plan.assignments] == calls
        assert {entry.candidate_id for entry in plan.assignments if entry.candidate_id} <= admitted


def test_repeated_full_solves_reproduce_the_selections_and_normalizers():
    first = run()
    second = run()
    assert first.objective == second.objective
    assert [plan.assignments for plan in first.plans] == [plan.assignments for plan in second.plans]
    assert [entry.candidates for entry in first.pool.orders] == [entry.candidates for entry in second.pool.orders]


def test_global_respects_finite_new_stock_and_explicit_unassigned_orders():
    item = _product("ITEM", (8, 8, 8), 50)
    box = _carton("NEW", (8, 8, 8), 1, 50, 10)
    orders = (_order("A", ("ITEM", 1)), _order("B", ("ITEM", 1)))
    snapshot = Snapshot(orders, (item,), (box,))
    global_plan = run(snapshot, kind="optimization").plans[0]
    assert len(global_plan.assignments) == 2
    assert sum(assignment.candidate_id is not None for assignment in global_plan.assignments) == 1
    assert global_plan.metrics.assigned_orders == global_plan.metrics.unassigned_orders == 1
    assert global_plan.metrics.assigned_items == global_plan.metrics.unassigned_items == 1
    assert global_plan.inventory_usage[0].allocated == 1
    assert global_plan.inventory_usage[0].remaining == 0


def test_multi_carton_coefficients_consume_every_unit_and_keep_weighted_metrics():
    item = _product("ITEM", (8, 8, 8), 50)
    box = _carton("NEW", (10, 8, 8), 3, 50, 20)
    orders = (_order("DOUBLE", ("ITEM", 2)), _order("SINGLE", ("ITEM", 1)))
    global_plan = run(Snapshot(orders, (item,), (box,)), kind="optimization").plans[0]
    assert stock_pattern(global_plan) == {"DOUBLE": {"NEW": 2}, "SINGLE": {"NEW": 1}}
    totals = global_plan.metrics.totals
    assert totals.cartons == totals.new_cartons == 3 and totals.recovered_cartons == 0
    assert totals.packaging_cost_minor == totals.carton_unit_cost_minor == 150
    assert totals.preparation_cost_minor == 0
    assert totals.known_new_material_mass_g == 60
    assert totals.internal_volume_mm3 == 1920
    assert totals.occupied_product_volume_mm3 == 1536
    assert totals.void_volume_mm3 == 384
    assert totals.utilization_percent == 80 and totals.void_percent == 20
    assert global_plan.metrics.independent_validator_violations == global_plan.metrics.aggregate_inventory_violations == 0
    assert global_plan.inventory_usage[0].allocated == 3


@pytest.mark.parametrize("approval", ["rejected", "pending"])
def test_recovered_without_approval_excluded_from_all_strategies(approval):
    fixture = contention_fixture()
    unavailable = fixture.cartons[-1].model_copy(update={"approval": approval})
    result = run(replace(fixture, cartons=(fixture.cartons[0], unavailable)))
    assert result.pool.candidate_count == 1
    for plan in result.plans:
        assert stock_pattern(plan) == {"STOCK-01": {"NEW-SMALL": 1}, "STOCK-02": {}}
        assert plan.assignments[1].reason == "no_candidate_found"
    assert any(
        item.code in {"carton_rejected", "recovered_not_approved"} for item in result.pool.orders[1].diagnostics
    )


def test_no_eligible_candidates_returns_solved_zero_coverage_without_false_savings():
    fixture = contention_fixture()
    result = run(replace(fixture, cartons=()))
    global_plan = result.plans[-1]
    assert global_plan.solution_available
    assert global_plan.solver.fulfillment.status == "OPTIMAL"
    assert global_plan.metrics.assigned_orders == 0
    assert global_plan.metrics.totals.void_percent is None
    assert all(entry.reason == "no_candidate_found" for entry in global_plan.assignments)
    for comparison in result.comparisons:
        assert not comparison.matched_order_ids and comparison.matched_cost_savings_minor is None


def mode_fixture(unknown=False):
    item = _product("ITEM", (8, 8, 8), 50)
    boxes = (
        _carton("CHEAP", (40, 40, 40), 1, 100, 900),
        _carton("LIGHT", (10, 10, 10), 1, 500, None if unknown else 10),
        _carton("MIDDLE", (12, 12, 12), 1, 150, 100),
    )
    return Snapshot((_order("TEST", ("ITEM", 1)),), (item,), boxes)


@pytest.mark.parametrize(("mode", "sku"), [
    ("cost-first", "CHEAP"), ("eco-first", "LIGHT"), ("balanced", "MIDDLE"),
])
def test_modes_make_distinct_choices_under_hand_checkable_tradeoffs(mode, sku):
    result = run(mode_fixture(), mode=mode, kind="optimization")
    assert stock_pattern(result.plans[0]) == {"TEST": {sku: 1}}
    assert result.objective.material_basis == "known_new_material_mass_g"
    assert result.plans[0].solver.objective.status == "OPTIMAL"


def test_unknown_new_mass_switches_whole_pool_to_a_consistent_count_proxy():
    result = run(mode_fixture(unknown=True), mode="eco-first")
    assert result.objective.material_basis == "new_carton_count_proxy"
    assert result.objective.reference_maxima.material == 1
    for plan in result.plans:
        assert plan.metrics.material_indicator_value == 1
    assert result.plans[0].metrics.totals.known_new_material_mass_g is None
    assert any("material proxy" in warning for warning in result.warnings)


def test_exact_primary_cost_and_zero_normalizers_with_large_supported_values():
    item = _product("ITEM", (2_000_000_000, 2_000_000_000, 1), 5)
    boxes = (
        _carton("CHEAP", (2_000_000_000, 2_000_000_000, 1), 1, 2_000_000_000, 100),
        _carton("OTHER", (2_000_000_000, 2_000_000_000, 2), 1, 2_000_000_001, 10),
    )
    inputs = Snapshot((_order("LARGE", ("ITEM", 1)),), (item,), boxes)
    result = run(inputs, kind="optimization")
    assert stock_pattern(result.plans[0]) == {"LARGE": {"CHEAP": 1}}
    assert result.plans[0].solver.objective.status == "OPTIMAL"
    free = _carton("FREE", (2, 2, 2), 1, 0, None, recovered=True, individual=True)
    item = _product("ITEM", (2, 2, 2), 5)
    result = run(Snapshot((_order("FREE", ("ITEM", 1)),), (item,), (free,)), mode="balanced", kind="optimization")
    assert result.plans[0].solver.objective_value == 0


def test_validator_rechecks_geometries_and_counts_unique_assets_across_orders():
    snapshot = contention_fixture()
    inputs = packing_inputs(snapshot)
    pool = build_pool(inputs, PackConfig())
    overstock = {
        entry.order_id: next(candidate for candidate in entry.candidates if candidate.carton_usage[0].sku == "REC-ONLY")
        for entry in pool.orders
    }
    geometry, inventory = validate_plan(snapshot, inputs, pool, overstock)
    assert not geometry
    assert {issue.code for issue in inventory} == {"aggregate_stock", "aggregate_asset"}
    order = pool.orders[0]
    candidate = order.candidates[0]
    box = candidate.layout.cartons[0]
    invalid = replace(box.placements[0], envelope_origin_mm=(-1, 0, 0))
    tampered = replace(candidate, layout=replace(candidate.layout, cartons=(replace(box, placements=(invalid,)),)))
    geometry, _ = validate_plan(snapshot, inputs, pool, {order.order_id: tampered})
    assert {"coordinates", "candidate_pool"} <= {issue.code for issue in geometry}


def test_candidate_gate_filters_invalid_geometry_even_with_a_valid_flag(monkeypatch):
    original = pool_module.generate_candidates

    def corrupt(inputs, config):
        result = original(inputs, config)
        candidate = result.candidates[0]
        box = candidate.layout.cartons[0]
        placement = replace(box.placements[0], envelope_origin_mm=(-1, 0, 0))
        bad = replace(candidate, layout=replace(candidate.layout, cartons=(replace(box, placements=(placement,)),)))
        return replace(result, candidates=(bad,))

    monkeypatch.setattr(pool_module, "generate_candidates", corrupt)
    result = run()
    assert result.pool.candidate_count == 0 and result.pool.rejected_by_pool_validation == 2
    assert result.plans[-1].metrics.assigned_orders == 0


def test_invalid_selected_plan_is_discarded_before_publication(monkeypatch):
    def overallocated(pool, *_):
        choices = {
            entry.order_id: next(candidate for candidate in entry.candidates if candidate.carton_usage[0].sku == "REC-ONLY")
            for entry in pool.orders
        }
        return Allocation("global", choices, 0)

    monkeypatch.setattr(service, "global_allocate", overallocated)
    with pytest.raises(DataError, match="plan was discarded") as failure:
        run(kind="optimization")
    assert failure.value.status == 500


def test_second_stage_timeout_retains_first_stage_incumbent_and_reports_actual_status(monkeypatch):
    original = allocation._solve_stage

    def interrupt(model, choices, limit, objective=None):
        if objective is None:
            result = original(model, choices, limit)
            return replace(result, report=replace(result.report, status="FEASIBLE"))
        return allocation._Attempt(Stage("UNKNOWN", limit), None)

    monkeypatch.setattr(allocation, "_solve_stage", interrupt)
    plan = run(kind="optimization").plans[0]
    assert plan.solution_available and plan.metrics.assigned_orders == 2
    assert plan.solver.selected_from == "stage_a"
    assert plan.solver.fulfillment.status == "FEASIBLE" and plan.solver.objective.status == "UNKNOWN"
    assert not plan.solver.max_fulfillment_proven and not plan.solver.objective_proven_at_coverage


def test_first_stage_without_incumbent_does_not_publish_success(monkeypatch):
    monkeypatch.setattr(allocation, "_solve_stage", lambda *_: allocation._Attempt(Stage("UNKNOWN", 1), None))
    result = run()
    plan = result.plans[-1]
    assert not plan.solution_available and plan.solver.selected_from == "no_incumbent"
    assert plan.solver.fulfillment.status == "UNKNOWN" and plan.solver.objective.status == "NOT_RUN"
    assert not result.comparisons
    assert all(assignment.reason == "solver_no_incumbent" for assignment in plan.assignments)


def test_a_feasible_b_incumbent_with_a_worse_objective_is_not_used(monkeypatch):
    snapshot = mode_fixture()
    pool = build_pool(packing_inputs(snapshot), PackConfig())
    objective = objective_for(pool, "cost-first")
    cheap, expensive = sorted(pool.orders[0].candidates, key=objective.score)[::2]
    outcomes = iter((
        allocation._Attempt(Stage("FEASIBLE", 1, 1), {"TEST": cheap}),
        allocation._Attempt(Stage("FEASIBLE", 1, objective.score(expensive)), {"TEST": expensive}),
    ))
    monkeypatch.setattr(allocation, "_solve_stage", lambda *_: next(outcomes))
    result = global_allocate(pool, snapshot.cartons, objective, 1)
    assert result.selection == {"TEST": cheap}
    assert result.solver.objective_value == objective.score(cheap)


def test_real_short_solver_budget_statuses_are_reported_without_overclaiming():
    global_plan = run(performance_fixture(10), kind="optimization", time_ms=1).plans[0]
    solver = global_plan.solver
    assert solver.stage_time_limit_ms == 1
    assert solver.fulfillment.status in {"OPTIMAL", "FEASIBLE", "UNKNOWN"}
    assert solver.max_fulfillment_proven == (solver.fulfillment.status == "OPTIMAL")
    if not global_plan.solution_available:
        assert solver.objective.status == "NOT_RUN"
    else:
        assert solver.objective.status in {"OPTIMAL", "FEASIBLE", "UNKNOWN"}
        assert solver.objective_value is not None
