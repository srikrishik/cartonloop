from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from math import ceil
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator

from ..database import Database
from ..errors import DataError, Issue
from ..planning.history import get_run
from ..planning.usage import STARTER_ORDERS
from ..schemas import Nonnegative, Payload, Positive

ModuleId = Literal["more-orders", "batch-insights", "circular-planning"]
MAX_REPORT_PAISE = 2**52 - 1


@dataclass(frozen=True, slots=True)
class Feature:
    id: str
    name: str
    availability: Literal["implemented", "proposed-module", "planned"]
    description: str
    monthly_fee_minor: int = 0
    extra_monthly_orders: int = 0


FEATURES = (
    Feature("catalogue", "Product and carton catalogue", "implemented", "Manual entry, CSV imports, and recorded inventory."),
    Feature("packing", "Validated carton fit", "implemented", "Item coverage, allowed rotations, payload and independent layout validation."),
    Feature("protection", "Handling and protection checks", "implemented", "Clearance, stacking restrictions, and manual-review warnings are included."),
    Feature("guide", "Packing instructions", "implemented", "Inspect saved placements in 3D or in the packing table."),
    Feature("more-orders", "Additional order allowance", "proposed-module", "Proposed extra capacity for 200 optimized orders per month.", 14_900, 200),
    Feature("batch-insights", "Batch workflow and benchmarks", "proposed-module", "Proposed commercial bundle for existing CP-SAT, benchmark and history tools.", 9_900),
    Feature("circular-planning", "Recovered stock and scenarios", "proposed-module", "Proposed commercial bundle for existing recovery allocation and shortage previews.", 7_900),
    Feature("scanning", "Camera-based measurement", "planned", "Future assisted measurement with manual confirmation."),
    Feature("dielines", "Custom carton dielines", "implemented", "Size a carton from a saved validated layout and export a conceptual SVG."),
    Feature("carbon", "Packaging carbon estimates", "implemented", "Compare matched benchmark orders using recorded mass and documented factors."),
)
MODULES = {entry.id: entry for entry in FEATURES if entry.availability == "proposed-module"}


class QuoteRequest(Payload):
    modules: Annotated[list[ModuleId], Field(max_length=3)] = Field(default_factory=list)

    @field_validator("modules")
    @classmethod
    def distinct_modules(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Select each module at most once.")
        return value


@dataclass(frozen=True, slots=True)
class Quote:
    currency: Literal["INR"]
    starter_monthly_fee_minor: int
    starter_monthly_orders: int
    modules: tuple[Feature, ...]
    monthly_service_fee_minor: int
    proposed_monthly_orders: int


def quote_modules(module_ids: list[ModuleId]) -> Quote:
    modules = tuple(MODULES[module_id] for module_id in module_ids)
    return Quote(
        "INR", 0, STARTER_ORDERS, modules, sum(entry.monthly_fee_minor for entry in modules),
        STARTER_ORDERS + sum(entry.extra_monthly_orders for entry in modules),
    )


class ManualCosts(Payload):
    source: Literal["manual"]
    baseline_per_order_minor: Nonnegative
    optimized_per_order_minor: Nonnegative


class BenchmarkCosts(Payload):
    source: Literal["benchmark"]
    run_id: UUID
    baseline: Literal["conventional", "independent"]


class SavingsRequest(QuoteRequest):
    costs: Annotated[ManualCosts | BenchmarkCosts, Field(discriminator="source")]
    monthly_shipments: Positive
    monthly_operating_expenses_minor: Nonnegative = 0


@dataclass(frozen=True, slots=True)
class Savings:
    quote: Quote
    source: Literal["manual", "benchmark"]
    benchmark_run_id: UUID | None
    baseline_strategy: str | None
    matched_orders: tuple[str, ...]
    baseline_per_order_minor: int
    optimized_per_order_minor: int
    monthly_shipments: int
    monthly_operating_expenses_minor: int
    gross_monthly_minor: int
    net_monthly_minor: int
    annualized_net_minor: int
    break_even_shipments: int | None
    packaging_reduction_percent: float | None


def calculate_savings(database: Database, request: SavingsRequest) -> Savings:
    costs = request.costs
    matched = ()
    if isinstance(costs, ManualCosts):
        before, after = costs.baseline_per_order_minor, costs.optimized_per_order_minor
    else:
        run = get_run(database, costs.run_id)
        pair = next((item for item in run.comparisons if item.reference_strategy == costs.baseline), None)
        if run.kind != "benchmark" or pair is None or not pair.matched_order_ids or not pair.matched_reference or not pair.matched_result:
            raise DataError(422, Issue(field="run_id", message="This benchmark has no comparable costs on matched assigned orders."))
        matched = pair.matched_order_ids
        before, after = pair.matched_reference.packaging_cost_minor, pair.matched_result.packaging_cost_minor

    count = len(matched) or 1
    proposed = quote_modules(request.modules)
    overhead = proposed.monthly_service_fee_minor + request.monthly_operating_expenses_minor
    delta = before - after
    gross = _round_paise(delta * request.monthly_shipments, count)
    net = gross - overhead
    break_even = ceil(Fraction(overhead * count, delta)) if delta > 0 else None
    if abs(net * 12) > MAX_REPORT_PAISE or abs(gross) > MAX_REPORT_PAISE or (break_even or 0) > MAX_REPORT_PAISE:
        raise DataError(422, Issue(field="monthly_shipments", message="These inputs exceed the supported estimate display range."))
    reduction = (
        float((Decimal(100) * delta / before).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        if before else None
    )
    return Savings(
        proposed, costs.source, costs.run_id if isinstance(costs, BenchmarkCosts) else None,
        costs.baseline if isinstance(costs, BenchmarkCosts) else None, matched,
        _round_paise(before, count), _round_paise(after, count), request.monthly_shipments,
        request.monthly_operating_expenses_minor, gross, net, 12 * net, break_even, reduction,
    )


def _round_paise(total: int, denominator: int) -> int:
    magnitude, remainder = divmod(abs(total), denominator)
    rounded = magnitude + (remainder * 2 >= denominator)
    return rounded if total >= 0 else -rounded
