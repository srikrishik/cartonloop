from dataclasses import replace
from time import perf_counter_ns

from ..packing.candidates import generate_candidates
from ..packing.metrics import measure_candidate
from ..packing.models import Finding, PackConfig, PackingInput
from ..packing.validator import validate_candidate
from .models import OrderPool, Pool


def elapsed_ms(started_ns: int) -> float:
    return round((perf_counter_ns() - started_ns) / 1_000_000, 3)


def build_pool(inputs: dict[str, PackingInput], packing: PackConfig) -> Pool:
    started = perf_counter_ns()
    orders = []
    for order_id, entry in sorted(inputs.items()):
        generated = generate_candidates(entry, packing)
        admitted = []
        issues = []
        seen_ids = set()
        rejected = 0
        for candidate in generated.candidates:
            validation = validate_candidate(entry, candidate.layout)
            if not validation.valid or candidate.candidate_id in seen_ids:
                rejected += 1
                issues.extend(validation.issues or (Finding("duplicate_candidate_id", "Candidate identity was repeated."),))
                continue
            seen_ids.add(candidate.candidate_id)
            usage, metrics = measure_candidate(entry, candidate.layout)
            admitted.append(replace(candidate, carton_usage=usage, metrics=metrics, validation=validation))
        orders.append(OrderPool(
            order_id, tuple(admitted), generated.limits, generated.statistics,
            generated.truncation_reasons, tuple(issues) + generated.diagnostics, generated.diagnostics_omitted, rejected,
        ))
    return Pool(
        tuple(orders), sum(len(order.candidates) for order in orders),
        sum(order.rejected_by_pool_validation for order in orders), elapsed_ms(started),
    )
