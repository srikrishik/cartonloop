from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field

from ..schemas import Carton, Identifier, Payload, Product, Rotation

Axes = tuple[int, int, int]
MAX_ITEMS = 10
MAX_CATALOGUE_CARTONS = 200
MAX_CARTON_TYPES = 24
MAX_ORDERINGS = 4
MAX_PLACEMENT_CHECKS = 60_000
MAX_DIAGNOSTICS = 60


class PackConfig(Payload):
    max_candidates: Annotated[int, Field(strict=True, ge=1, le=40)] = 12
    max_cartons_per_candidate: Annotated[int, Field(strict=True, ge=1, le=MAX_ITEMS)] = MAX_ITEMS


class PackRequest(PackConfig):
    order_id: Identifier


@dataclass(frozen=True, slots=True)
class Item:
    instance_id: str
    product: Product

    @property
    def dimensions_mm(self) -> Axes:
        return self.product.length_mm, self.product.width_mm, self.product.height_mm


@dataclass(frozen=True, slots=True)
class PackingInput:
    order_id: str
    items: tuple[Item, ...]
    cartons: tuple[Carton, ...]

    def __post_init__(self) -> None:
        if not 1 <= len(self.items) <= MAX_ITEMS or len(self.cartons) > MAX_CATALOGUE_CARTONS:
            raise ValueError("Packing input exceeds the supported catalogue or order size.")
        if len({item.instance_id for item in self.items}) != len(self.items):
            raise ValueError("Packing item instance IDs must be unique.")
        if len({carton.sku for carton in self.cartons}) != len(self.cartons):
            raise ValueError("Packing carton SKUs must be unique.")


@dataclass(frozen=True, slots=True)
class Placement:
    item_id: str
    product_sku: str
    rotation: Rotation
    original_dimensions_mm: Axes
    oriented_dimensions_mm: Axes
    clearance_mm: int
    envelope_origin_mm: Axes
    envelope_dimensions_mm: Axes
    product_origin_mm: Axes
    mass_g: int
    supported_by: str | None = None


@dataclass(frozen=True, slots=True)
class PackedCarton:
    instance_id: str
    carton: Carton
    placements: tuple[Placement, ...]


@dataclass(frozen=True, slots=True)
class Layout:
    order_id: str
    cartons: tuple[PackedCarton, ...]


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    message: str
    carton_sku: str | None = None
    carton_instance_id: str | None = None
    item_id: str | None = None


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    issues: tuple[Finding, ...]
    manual_review_required: bool
    warnings: tuple[Finding, ...]


@dataclass(frozen=True, slots=True)
class CartonUsage:
    sku: str
    quantity: int


@dataclass(frozen=True, slots=True)
class Metrics:
    total_product_mass_g: int
    carton_count: int
    total_carton_tare_g: int
    internal_volume_mm3: int
    occupied_product_volume_mm3: int
    padded_envelope_volume_mm3: int
    unoccupied_product_volume_mm3: int
    utilization_percent: float
    carton_unit_cost_total_minor: int
    preparation_cost_total_minor: int
    declared_packaging_cost_minor: int
    new_carton_count: int
    recovered_carton_count: int
    known_new_carton_material_mass_g: int | None


@dataclass(frozen=True, slots=True)
class Candidate:
    candidate_id: str
    layout: Layout
    carton_usage: tuple[CartonUsage, ...]
    metrics: Metrics
    validation: ValidationResult
    explanations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SearchLimits:
    max_items: int
    max_catalogue_cartons: int
    max_carton_types: int
    max_item_orderings: int
    max_placement_checks: int
    max_candidates: int
    max_cartons_per_candidate: int


@dataclass(frozen=True, slots=True)
class SearchStats:
    carton_records: int
    eligible_carton_types: int
    considered_carton_types: int
    item_orderings: int
    trials_started: int
    incomplete_trials: int
    interrupted_trials: int
    complete_layouts: int
    feasible_layouts: int
    rejected_layouts: int
    equivalent_layouts: int
    unique_candidates: int
    returned_candidates: int
    omitted_candidates: int
    placement_checks: int
    elapsed_ms: float


@dataclass(frozen=True, slots=True)
class GenerationResult:
    order_id: str
    status: Literal["candidates_found", "no_candidate_found"]
    advisory: bool
    limits: SearchLimits
    statistics: SearchStats
    truncation_reasons: tuple[str, ...]
    diagnostics: tuple[Finding, ...]
    diagnostics_omitted: int
    candidates: tuple[Candidate, ...]
