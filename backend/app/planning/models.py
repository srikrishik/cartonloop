from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator

from ..packing.models import Candidate, CartonUsage, Finding, PackConfig, SearchLimits, SearchStats
from ..schemas import Carton, Identifier, Nonnegative, Order, Payload, Product

MAX_ORDERS = 50
Mode = Literal["cost-first", "eco-first", "balanced"]
Strategy = Literal["conventional", "independent", "global"]
RunKind = Literal["optimization", "benchmark", "scenario"]
MaterialBasis = Literal["known_new_material_mass_g", "new_carton_count_proxy"]
StageLimit = Annotated[int, Field(strict=True, ge=1, le=5000)]


class BatchRequest(Payload):
    order_ids: Annotated[list[Identifier], Field(min_length=1, max_length=MAX_ORDERS)]
    mode: Mode = "balanced"
    packing: PackConfig = Field(default_factory=PackConfig)
    stage_time_limit_ms: StageLimit = 1000

    @field_validator("order_ids")
    @classmethod
    def distinct_orders(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Each order ID may appear only once.")
        return values


class StockOverride(Payload):
    sku: Identifier
    stock: Nonnegative


class ScenarioRequest(Payload):
    base_run_id: UUID
    stock_overrides: Annotated[list[StockOverride], Field(min_length=1, max_length=200)]
    mode: Mode | None = None

    @field_validator("stock_overrides")
    @classmethod
    def distinct_cartons(cls, values: list[StockOverride]) -> list[StockOverride]:
        if len(values) != len({entry.sku for entry in values}):
            raise ValueError("Each carton SKU may be overridden only once.")
        return values


@dataclass(frozen=True, slots=True)
class Snapshot:
    orders: tuple[Order, ...]
    products: tuple[Product, ...]
    cartons: tuple[Carton, ...]


@dataclass(frozen=True, slots=True)
class OrderPool:
    order_id: str
    candidates: tuple[Candidate, ...]
    search_limits: SearchLimits
    search_statistics: SearchStats
    truncation_reasons: tuple[str, ...]
    diagnostics: tuple[Finding, ...]
    diagnostics_omitted: int
    rejected_by_pool_validation: int


@dataclass(frozen=True, slots=True)
class Pool:
    orders: tuple[OrderPool, ...]
    candidate_count: int
    rejected_by_pool_validation: int
    generation_ms: float


@dataclass(frozen=True, slots=True)
class Components:
    cost_minor: int
    material: int
    void_mm3: int


@dataclass(frozen=True, slots=True)
class ObjectiveDefinition:
    mode: Mode
    material_basis: MaterialBasis
    reference_maxima: Components
    weights: Components
    normalization_scale: int
    primary_multiplier: int
    formula: str


@dataclass(frozen=True, slots=True)
class Stage:
    status: str
    elapsed_ms: float
    objective_value: int | None = None
    best_bound: float | None = None
    relative_gap: float | None = None


@dataclass(frozen=True, slots=True)
class SolverReport:
    fulfillment: Stage
    objective: Stage
    selected_from: Literal["stage_a", "stage_b", "no_incumbent"]
    max_fulfillment_proven: bool
    objective_proven_at_coverage: bool
    objective_value: int | None
    stage_time_limit_ms: int
    workers: int
    random_seed: int
    ortools_version: str


@dataclass(frozen=True, slots=True)
class Totals:
    packaging_cost_minor: int
    carton_unit_cost_minor: int
    preparation_cost_minor: int
    cartons: int
    new_cartons: int
    recovered_cartons: int
    internal_volume_mm3: int
    occupied_product_volume_mm3: int
    void_volume_mm3: int
    utilization_percent: float | None
    void_percent: float | None
    known_new_material_mass_g: int | None


@dataclass(frozen=True, slots=True)
class PlanMetrics:
    requested_orders: int
    assigned_orders: int
    unassigned_orders: int
    requested_items: int
    assigned_items: int
    unassigned_items: int
    coverage_percent: float
    totals: Totals
    material_indicator_value: int
    independent_validator_violations: int
    aggregate_inventory_violations: int


@dataclass(frozen=True, slots=True)
class Assignment:
    order_id: str
    candidate_id: str | None
    carton_usage: tuple[CartonUsage, ...]
    reason: str
    explanations: tuple[str, ...]
    blocked_carton_skus: tuple[str, ...] = ()
    manual_review_required: bool = False
    warnings: tuple[Finding, ...] = ()


@dataclass(frozen=True, slots=True)
class InventoryUse:
    sku: str
    available: int
    allocated: int
    remaining: int
    individual_asset: bool


@dataclass(frozen=True, slots=True)
class Plan:
    strategy: Strategy
    solution_available: bool
    assignments: tuple[Assignment, ...]
    inventory_usage: tuple[InventoryUse, ...]
    metrics: PlanMetrics
    candidate_count: int
    candidate_generation_ms: float
    allocation_ms: float
    solver: SolverReport | None


@dataclass(frozen=True, slots=True)
class Comparison:
    reference_strategy: Strategy
    reference_assigned_orders: int
    result_assigned_orders: int
    coverage_delta_orders: int
    coverage_delta_points: float
    matched_order_ids: tuple[str, ...]
    matched_reference: Totals | None
    matched_result: Totals | None
    matched_cost_savings_minor: int | None
    matched_void_delta_mm3: int | None
    matched_new_carton_delta: int | None
    matched_recovered_carton_delta: int | None
    matched_known_new_mass_delta_g: int | None


@dataclass(frozen=True, slots=True)
class InventoryOverrideChange:
    sku: str
    original_stock: int
    scenario_stock: int


@dataclass(frozen=True, slots=True)
class AssignmentChange:
    order_id: str
    previous_candidate_id: str | None
    current_candidate_id: str | None
    previous_cartons: tuple[CartonUsage, ...]
    current_cartons: tuple[CartonUsage, ...]
    current_reason: str


@dataclass(frozen=True, slots=True)
class ScenarioDetails:
    original_mode: Mode
    inventory_changes: tuple[InventoryOverrideChange, ...]
    assignment_changes: tuple[AssignmentChange, ...]
    newly_unassigned_order_ids: tuple[str, ...]
    newly_assigned_order_ids: tuple[str, ...]
    original_totals: Totals | None
    scenario_totals: Totals | None
    comparison: Comparison | None


@dataclass(frozen=True, slots=True)
class Run:
    schema_version: int
    run_id: UUID
    created_at: datetime
    kind: RunKind
    parent_run_id: UUID | None
    advisory: bool
    snapshot: Snapshot
    packing: PackConfig
    stage_time_limit_ms: int
    objective: ObjectiveDefinition
    pool: Pool
    plans: tuple[Plan, ...]
    comparisons: tuple[Comparison, ...]
    scenario: ScenarioDetails | None
    total_planning_ms: float
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RunSummary:
    run_id: UUID
    created_at: datetime
    kind: RunKind
    mode: Mode
    parent_run_id: UUID | None
    requested_orders: int
    global_assigned_orders: int
    solution_available: bool
