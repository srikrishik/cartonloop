import argparse
import json
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import repository
from ..cli import FIXTURES, SHOWCASE_FIXTURES, seed_demo
from ..database import Database
from ..packing.models import PackConfig
from ..repository import Resource
from .fixtures import contention_fixture, performance_fixture
from .models import MAX_ORDERS, BatchRequest, Run, ScenarioRequest, StockOverride
from .service import create_batch, create_scenario, plan_snapshot


def _summary(dataset: str, run: Run, include_assignments: bool) -> dict:
    return {
        "synthetic_dataset": dataset,
        "mode": run.objective.mode,
        "material_basis": run.objective.material_basis,
        "candidate_count": run.pool.candidate_count,
        "candidate_generation_ms": run.pool.generation_ms,
        "total_planning_ms": run.total_planning_ms,
        "plans": [{
            "strategy": plan.strategy,
            "allocation_ms": plan.allocation_ms,
            "metrics": asdict(plan.metrics),
            "solver": asdict(plan.solver) if plan.solver else None,
            **({"assignments": [{
                "order_id": assignment.order_id,
                "candidate_id": assignment.candidate_id,
                "cartons": [asdict(use) for use in assignment.carton_usage],
                "reason": assignment.reason,
                "manual_review_required": assignment.manual_review_required,
            } for assignment in plan.assignments]} if include_assignments else {}),
        } for plan in run.plans],
        "comparisons": [asdict(comparison) for comparison in run.comparisons],
        "scenario": asdict(run.scenario) if run.scenario else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark CartonLoop using only isolated synthetic data.")
    parser.add_argument("--mode", choices=["cost-first", "eco-first", "balanced"], default="cost-first")
    parser.add_argument("--sizes", type=int, nargs="*", default=[4, 10, 25, 50], help="Scale batches to run. Pass no sizes to skip them.")
    parser.add_argument("--stage-time-limit-ms", type=int, default=1000)
    parser.add_argument("--showcase", action="store_true", help="Benchmark only the separate synthetic showcase.")
    args = parser.parse_args()
    if not 1 <= args.stage_time_limit_ms <= 5000 or any(not 1 <= size <= MAX_ORDERS for size in args.sizes):
        parser.error(f"Use scale sizes 1–{MAX_ORDERS} and a per-stage limit of 1–5000 ms.")

    with TemporaryDirectory(prefix="cartonloop-planning-") as temporary:
        database = Database(Path(temporary) / "demo.sqlite3")
        seed_demo(database, SHOWCASE_FIXTURES if args.showcase else FIXTURES)
        with database.connect() as connection:
            orders = repository.list_records(connection, Resource.ORDERS)
        demo = create_batch(database, BatchRequest(
            order_ids=[order.order_id for order in orders], mode=args.mode, stage_time_limit_ms=args.stage_time_limit_ms,
        ), "benchmark")
        if args.showcase:
            print(json.dumps(_summary("showcase", demo, True), indent=2))
            return
        shortage = create_scenario(database, ScenarioRequest(
            base_run_id=demo.run_id, stock_overrides=[StockOverride(sku="DEMO-REC-01", stock=0)],
        ))

    def benchmark(inputs):
        return plan_snapshot(inputs, args.mode, PackConfig(), args.stage_time_limit_ms, "benchmark")

    results = [
        _summary("existing four-order demo", demo, True),
        _summary("same demo with DEMO-REC-01 unavailable", shortage, True),
        _summary("two-order scarce recovered carton", benchmark(contention_fixture()), True),
    ]
    for size in args.sizes:
        results.append(_summary(f"varied scale batch of {size} orders", benchmark(performance_fixture(size)), False))
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
