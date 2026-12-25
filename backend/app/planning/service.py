from datetime import UTC, datetime
from time import perf_counter_ns
from uuid import UUID, uuid4

from ..database import Database
from ..errors import DataError, Issue
from ..packing.models import PackConfig
from .allocation import Allocation, global_allocate, sequential
from .analytics import compare_plans, plan_metrics
from .explanations import describe_plan, selection_from_plan
from .history import get_run, save_run
from .models import (
    AssignmentChange, BatchRequest, InventoryOverrideChange, Mode, Plan, Pool, Run, RunKind, ScenarioDetails,
    ScenarioRequest, Snapshot,
)
from .objectives import objective_for
from .pool import build_pool, elapsed_ms
from .snapshot import apply_overrides, load_snapshot, packing_inputs
from .usage import BatchCharge
from .validation import validate_plan


def _scenario_details(
    parent: Run, current: Plan, current_pool: Pool, overrides: tuple[InventoryOverrideChange, ...],
) -> ScenarioDetails:
    original = next(plan for plan in parent.plans if plan.strategy == "global")
    before = selection_from_plan(original, parent.pool)
    after = selection_from_plan(current, current_pool)
    previous = {assignment.order_id: assignment for assignment in original.assignments}
    changes = tuple(
        AssignmentChange(
            entry.order_id, old.candidate_id, entry.candidate_id, old.carton_usage, entry.carton_usage, entry.reason,
        )
        for entry in current.assignments
        if (old := previous[entry.order_id]).candidate_id != entry.candidate_id or old.reason != entry.reason
    )
    comparable = original.solution_available and current.solution_available
    return ScenarioDetails(
        parent.objective.mode, overrides, changes,
        tuple(sorted(before.keys() - after.keys())) if comparable else (),
        tuple(sorted(after.keys() - before.keys())) if comparable else (),
        original.metrics.totals if original.solution_available else None,
        current.metrics.totals if current.solution_available else None,
        compare_plans(original, before, after) if comparable else None,
    )


def plan_snapshot(
    snapshot: Snapshot, mode: Mode, packing: PackConfig, stage_limit: int, kind: RunKind,
    *, parent: Run | None = None, overrides: tuple[InventoryOverrideChange, ...] = (), started: int | None = None,
) -> Run:
    started = perf_counter_ns() if started is None else started
    inputs = packing_inputs(snapshot)
    pool = build_pool(inputs, packing)
    objective = objective_for(pool, mode)

    allocations: list[Allocation] = []
    if kind == "benchmark":
        allocations.extend(sequential(pool, snapshot.cartons, objective, strategy) for strategy in ("conventional", "independent"))
    allocations.append(global_allocate(pool, snapshot.cartons, objective, stage_limit))

    plans = []
    selected_by_strategy = {}
    for allocation in allocations:
        selection = allocation.selection or {}
        geometry, inventory = validate_plan(snapshot, inputs, pool, selection)
        if geometry or inventory:
            raise DataError(500, Issue(
                field="plan",
                message=f"Independent plan validation rejected {len(geometry)} placement and "
                        f"{len(inventory)} inventory issue(s). This plan was discarded.",
            ))
        assignments, usage = describe_plan(snapshot, pool, allocation, objective)
        plans.append(Plan(
            allocation.strategy, allocation.selection is not None, assignments, usage,
            plan_metrics(snapshot, selection, objective.definition.material_basis), pool.candidate_count,
            pool.generation_ms, allocation.elapsed_ms, allocation.solver,
        ))
        selected_by_strategy[allocation.strategy] = selection
    global_plan = plans[-1]
    global_selection = selected_by_strategy["global"]
    globals_available = global_plan.solution_available
    comparisons = tuple(
        compare_plans(plan, selected_by_strategy[plan.strategy], global_selection) for plan in plans[:-1]
    ) if globals_available else ()
    warnings = [
        "Advisory allocation over a finite candidate pool and a saved stock snapshot.",
        "Modeled costs include declared carton and preparation costs only.",
    ]
    if pool.rejected_by_pool_validation:
        warnings.append(f"The independent pool gate excluded {pool.rejected_by_pool_validation} candidate(s).")
    if objective.definition.material_basis == "new_carton_count_proxy":
        warnings.append("The candidate pool has unknown new carton material mass. All objective scores use new carton count as the material proxy.")
    if any(assignment.manual_review_required for plan in plans for assignment in plan.assignments):
        warnings.append("Some assignments require manual review of product or carton notes before use.")
    if not global_plan.solver.max_fulfillment_proven:
        warnings.append("The solver did not prove maximum modeled fulfillment.")
    if globals_available and not global_plan.solver.objective_proven_at_coverage:
        warnings.append("The selected mode objective was not proven optimal at the reported coverage.")
    if not globals_available:
        warnings.append("The global solver returned no feasible incumbent. Its assignments and comparisons are unavailable.")
    if parent and mode != parent.objective.mode:
        warnings.append("This scenario changes the optimization mode as well as applying the recorded stock overrides.")

    scenario = _scenario_details(parent, global_plan, pool, overrides) if parent else None
    return Run(
        1, uuid4(), datetime.now(UTC), kind, parent.run_id if parent else None, True, snapshot, packing,
        stage_limit, objective.definition, pool, tuple(plans), comparisons, scenario, elapsed_ms(started), tuple(warnings),
    )


def create_batch(database: Database, request: BatchRequest, kind: RunKind, idempotency_key: UUID | None = None) -> Run:
    started = perf_counter_ns()
    charge = BatchCharge.for_request(request, kind, idempotency_key)
    existing = charge.admit(database)
    if existing is not None:
        return existing
    snapshot = load_snapshot(database, request.order_ids)
    run = plan_snapshot(snapshot, request.mode, request.packing, request.stage_time_limit_ms, kind, started=started)
    return charge.save(database, run)


def create_scenario(database: Database, request: ScenarioRequest) -> Run:
    started = perf_counter_ns()
    parent = get_run(database, request.base_run_id)
    revised, changes = apply_overrides(parent.snapshot, request.stock_overrides)
    run = plan_snapshot(
        revised, request.mode or parent.objective.mode, parent.packing, parent.stage_time_limit_ms,
        "scenario", parent=parent, overrides=changes, started=started,
    )
    save_run(database, run)
    return run
