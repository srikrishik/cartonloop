from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from ..database import Database
from ..errors import DataError, Issue
from ..packing.models import Candidate
from ..schemas import Name, Payload
from .history import get_run
from .selected import assigned_candidates

Kind = Literal["new", "recovered"]
Group = tuple[str, Kind]
SOURCE = "FEFCO, The carbon footprint of corrugated packaging 2021 (published 2022)"
SOURCE_URL = "https://www.fefco.org/sites/default/files/files/The%20carbon%20footprint%20of%20corrugated%20packaging%202021.pdf"
REFERENCE_BOUNDARY = "Cradle-to-grave European corrugated packaging, including biogenic effects and closed-loop recycling."
CORRUGATED = {"corrugated board", "corrugated cardboard"}


class MaterialFactor(Payload):
    material: Name
    kind: Kind
    kg_co2e_per_kg: Annotated[Decimal, Field(gt=0, le=10_000, max_digits=12, decimal_places=6)]
    source: Name
    year: Annotated[int, Field(strict=True, ge=1900, le=2100)]
    geography: Name


class CarbonRequest(Payload):
    use_european_reference: StrictBool = False
    boundary: Name | None = None
    factors: Annotated[list[MaterialFactor], Field(max_length=200)] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_basis(self):
        if self.use_european_reference and (self.factors or self.boundary):
            self.reject("factors", "Use the European reference on its own, or supply factors under a common documented boundary.")
        if self.factors and self.boundary is None:
            self.reject("boundary", "Document the system boundary shared by all supplied factors.")
        if len({(entry.material.casefold(), entry.kind) for entry in self.factors}) != len(self.factors):
            self.reject("factors", "Enter only one factor for each material and carton source.")
        return self


@dataclass(frozen=True, slots=True)
class Factor:
    kg_co2e_per_kg: Decimal
    source: str
    year: int
    geography: str
    source_url: str | None = None


EUROPEAN_REFERENCE = Factor(Decimal("0.491"), SOURCE, 2021, "Europe, industry average", SOURCE_URL)


@dataclass(frozen=True, slots=True)
class CarbonRow:
    material: str
    kind: Kind
    conventional_count: int
    optimized_count: int
    conventional_mass_g: int | None
    optimized_mass_g: int | None
    factor: Factor | None
    conventional_kg_co2e: Decimal | None
    optimized_kg_co2e: Decimal | None


@dataclass(frozen=True, slots=True)
class CarbonEstimate:
    matched_order_ids: tuple[str, ...]
    conventional_assigned_orders: int
    optimized_assigned_orders: int
    matched_items: int
    rows: tuple[CarbonRow, ...]
    boundary: str | None
    european_reference: Factor
    conventional_kg_co2e: Decimal | None
    optimized_kg_co2e: Decimal | None
    reduction_kg_co2e: Decimal | None
    reduction_percent: Decimal | None


def _mass_groups(selected: dict[str, Candidate], matched: tuple[str, ...]) -> dict[Group, list[int | None]]:
    amounts = defaultdict(list)
    for order_id in matched:
        for packed in selected[order_id].layout.cartons:
            carton = packed.carton
            amounts[(carton.material.casefold(), carton.kind)].append(carton.material_mass_g)
    return amounts


def _mass(values: list[int | None]) -> int | None:
    return None if None in values else sum(values)


def _kg_co2e(mass_g: int | None, factor: Factor | None) -> Decimal | None:
    if mass_g == 0:
        return Decimal(0)
    return Decimal(mass_g) / 1000 * factor.kg_co2e_per_kg if mass_g is not None and factor else None


def _total(values: list[Decimal | None]) -> Decimal | None:
    return sum(values, Decimal(0)) if values and None not in values else None


def estimate_carbon(database: Database, run_id: UUID, request: CarbonRequest) -> CarbonEstimate:
    run = get_run(database, run_id)
    if run.kind != "benchmark":
        raise DataError(422, Issue(field="run_id", message="Choose a saved benchmark to compare conventional and global packing."))
    plans = {plan.strategy: plan for plan in run.plans}
    conventional = assigned_candidates(run, plans["conventional"])
    optimized = assigned_candidates(run, plans["global"])
    matched = tuple(sorted(conventional.keys() & optimized.keys()))
    before = _mass_groups(conventional, matched)
    after = _mass_groups(optimized, matched)
    supplied = {
        (entry.material.casefold(), entry.kind): Factor(entry.kg_co2e_per_kg, entry.source, entry.year, entry.geography)
        for entry in request.factors
    }
    groups = before.keys() | after.keys()
    if supplied.keys() - groups:
        raise DataError(422, Issue(field="factors", message="Provide factors only for material and carton sources used on matched orders."))
    # Preserve the material spelling in the saved catalogue for display.
    names = {carton.material.casefold(): carton.material for carton in run.snapshot.cartons}
    rows = []
    for group in sorted(groups):
        material, kind = group
        before_values, after_values = before.get(group, []), after.get(group, [])
        reference = request.use_european_reference and kind == "new" and material in CORRUGATED
        factor = EUROPEAN_REFERENCE if reference else supplied.get(group)
        baseline_mass, optimized_mass = _mass(before_values), _mass(after_values)
        rows.append(CarbonRow(
            names.get(material, material), kind, len(before_values), len(after_values), baseline_mass, optimized_mass, factor,
            _kg_co2e(baseline_mass, factor), _kg_co2e(optimized_mass, factor),
        ))
    baseline = _total([entry.conventional_kg_co2e for entry in rows])
    result = _total([entry.optimized_kg_co2e for entry in rows])
    delta = baseline - result if baseline is not None and result is not None else None
    items = sum(len(carton.placements) for order_id in matched for carton in conventional[order_id].layout.cartons)
    return CarbonEstimate(
        matched, len(conventional), len(optimized), items, tuple(rows),
        REFERENCE_BOUNDARY if request.use_european_reference else request.boundary, EUROPEAN_REFERENCE,
        baseline, result, delta, (100 * delta / baseline).quantize(Decimal("0.0001")) if delta is not None and baseline else None,
    )
