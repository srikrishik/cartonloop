from dataclasses import dataclass

from ..errors import DataError, Issue
from ..packing.models import Candidate
from .models import Components, MaterialBasis, Mode, ObjectiveDefinition, Pool

MAX_COEFFICIENT_SUM = 2**61 - 1


@dataclass(frozen=True, slots=True)
class Objective:
    definition: ObjectiveDefinition
    coefficients: dict[str, int]

    def score(self, candidate: Candidate) -> int:
        return self.coefficients[candidate.candidate_id]


def _normalize(value: int, reference: int, scale: int) -> int:
    return (value * scale + reference // 2) // reference if reference else 0


def objective_for(pool: Pool, mode: Mode) -> Objective:
    candidates = tuple(candidate for order in pool.orders for candidate in order.candidates)
    basis: MaterialBasis = (
        "new_carton_count_proxy"
        if any(candidate.metrics.known_new_carton_material_mass_g is None for candidate in candidates)
        else "known_new_material_mass_g"
    )
    values = {
        candidate.candidate_id: Components(
            candidate.metrics.declared_packaging_cost_minor,
            candidate.metrics.new_carton_count if basis == "new_carton_count_proxy"
            else candidate.metrics.known_new_carton_material_mass_g,
            candidate.metrics.unoccupied_product_volume_mm3,
        )
        for candidate in candidates
    }
    references = Components(
        max((value.cost_minor for value in values.values()), default=0),
        max((value.material for value in values.values()), default=0),
        max((value.void_mm3 for value in values.values()), default=0),
    )
    if mode == "balanced":
        scale = 1000
        weights = Components(50, 30, 20)
        multiplier = 1
        formula = "50 * normalized_cost + 30 * normalized_material + 20 * normalized_void"
    else:
        scale = 100
        multiplier = 2 * scale * len(pool.orders) + 1
        if mode == "cost-first":
            weights = Components(0, 1, 1)
            formula = "primary_multiplier * cost_minor + normalized_material + normalized_void"
        else:
            weights = Components(1, 0, 1)
            formula = "primary_multiplier * material + normalized_cost + normalized_void"

    coefficients = {}
    for candidate_id, value in values.items():
        secondary = (
            weights.cost_minor * _normalize(value.cost_minor, references.cost_minor, scale)
            + weights.material * _normalize(value.material, references.material, scale)
            + weights.void_mm3 * _normalize(value.void_mm3, references.void_mm3, scale)
        )
        primary = value.cost_minor if mode == "cost-first" else value.material if mode == "eco-first" else 0
        coefficients[candidate_id] = multiplier * primary + secondary
    if any(score < 0 for score in coefficients.values()) or sum(coefficients.values()) > MAX_COEFFICIENT_SUM:
        raise DataError(422, Issue(field="mode", message="Objective values exceed the supported CP-SAT integer range."))
    definition = ObjectiveDefinition(mode, basis, references, weights, scale, multiplier, formula)
    return Objective(definition, coefficients)
