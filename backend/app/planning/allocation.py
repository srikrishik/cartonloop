from collections import defaultdict
from dataclasses import dataclass
from math import isfinite
from time import perf_counter_ns

import ortools
from ortools.sat.python import cp_model

from ..schemas import Carton
from ..packing.models import Candidate
from .models import Pool, SolverReport, Stage, Strategy
from .objectives import Objective
from .pool import elapsed_ms

WORKERS = 1
SEED = 0
Selection = dict[str, Candidate]


@dataclass(frozen=True, slots=True)
class Allocation:
    strategy: Strategy
    selection: Selection | None
    elapsed_ms: float
    solver: SolverReport | None = None


def availability(cartons: tuple[Carton, ...]) -> dict[str, int]:
    return {carton.sku: min(1, carton.stock) if carton.individual_asset else carton.stock for carton in cartons}


def conventional_key(candidate: Candidate) -> tuple:
    metrics = candidate.metrics
    return (
        metrics.recovered_carton_count > 0, metrics.carton_count, metrics.internal_volume_mm3,
        metrics.declared_packaging_cost_minor, candidate.candidate_id,
    )


def candidate_key(candidate: Candidate, strategy: Strategy, objective: Objective) -> tuple:
    if strategy == "conventional":
        return conventional_key(candidate)
    return objective.score(candidate), candidate.candidate_id


def shortfalls(candidate: Candidate, remaining: dict[str, int]) -> tuple[str, ...]:
    return tuple(use.sku for use in candidate.carton_usage if use.quantity > remaining.get(use.sku, 0))


def sequential(pool: Pool, cartons: tuple[Carton, ...], objective: Objective, strategy: Strategy) -> Allocation:
    started = perf_counter_ns()
    remaining = availability(cartons)
    selection = {}
    for entry in pool.orders:
        fitting = [candidate for candidate in entry.candidates if not shortfalls(candidate, remaining)]
        if not fitting:
            continue
        choice = min(fitting, key=lambda candidate: candidate_key(candidate, strategy, objective))
        selection[entry.order_id] = choice
        for use in choice.carton_usage:
            remaining[use.sku] -= use.quantity
    return Allocation(strategy, selection, elapsed_ms(started))


@dataclass(frozen=True, slots=True)
class _Attempt:
    report: Stage
    selection: Selection | None


def _solve_stage(
    model: cp_model.CpModel, choices: list[tuple[str, Candidate, cp_model.IntVar]],
    time_limit_ms: int, objective: Objective | None = None,
) -> _Attempt:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_ms / 1000
    solver.parameters.num_search_workers = WORKERS
    solver.parameters.random_seed = SEED
    status = solver.solve(model)
    name = solver.status_name(status)
    elapsed = round(solver.wall_time * 1000, 3)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return _Attempt(Stage(name, elapsed), None)

    selection = {order_id: candidate for order_id, candidate, variable in choices if solver.boolean_value(variable)}
    value = len(selection) if objective is None else sum(objective.score(candidate) for candidate in selection.values())
    bound = solver.best_objective_bound
    if not isfinite(bound):
        return _Attempt(Stage(name, elapsed, value), selection)
    return _Attempt(Stage(name, elapsed, value, bound, abs(value - bound) / max(1, abs(value))), selection)


def global_allocate(pool: Pool, cartons: tuple[Carton, ...], objective: Objective, time_limit_ms: int) -> Allocation:
    started = perf_counter_ns()
    model = cp_model.CpModel()
    choices = []
    unused = {}
    usage = defaultdict(list)
    for entry in pool.orders:
        unassigned = model.new_bool_var(f"unassigned_{entry.order_id}")
        unused[entry.order_id] = unassigned
        variables = [unassigned]
        for candidate in entry.candidates:
            variable = model.new_bool_var(candidate.candidate_id)
            variables.append(variable)
            choices.append((entry.order_id, candidate, variable))
            for use in candidate.carton_usage:
                usage[use.sku].append(variable * use.quantity)
        model.add_exactly_one(variables)
    for carton in cartons:
        if carton.sku in usage:
            used = sum(usage[carton.sku])
            model.add(used <= carton.stock)
            if carton.individual_asset:
                model.add(used <= 1)

    coverage = sum(variable for _, _, variable in choices)
    model.maximize(coverage)
    first = _solve_stage(model, choices, time_limit_ms)
    second = _Attempt(Stage("NOT_RUN", 0), None)
    selection = first.selection
    source = "no_incumbent"
    objective_value = None
    if selection is not None:
        source = "stage_a"
        baseline_score = sum(objective.score(candidate) for candidate in selection.values())
        objective_value = baseline_score
        model.add(coverage == len(selection))
        model.minimize(sum(objective.score(candidate) * variable for _, candidate, variable in choices))
        for order_id, candidate, variable in choices:
            selected = selection.get(order_id)
            model.add_hint(variable, selected is not None and selected.candidate_id == candidate.candidate_id)
        for order_id, variable in unused.items():
            model.add_hint(variable, order_id not in selection)
        second = _solve_stage(model, choices, time_limit_ms, objective)
        if second.selection is not None and second.report.objective_value < baseline_score:
            selection, source, objective_value = second.selection, "stage_b", second.report.objective_value
    report = SolverReport(
        first.report, second.report, source,
        first.report.status == "OPTIMAL",
        second.report.status == "OPTIMAL" and objective_value == second.report.objective_value,
        objective_value, time_limit_ms, WORKERS, SEED, ortools.__version__,
    )
    return Allocation("global", selection, elapsed_ms(started), report)
