import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from time import perf_counter_ns

from ..schemas import Carton
from .eligibility import carton_exclusion
from .engine import CheckBudget, PackingBin, SearchLimitReached, Sweep
from .explanations import explain_candidate, individual_fit_issue
from .geometry import inside_dimensions, volume
from .metrics import measure_candidate
from .models import (
    MAX_CATALOGUE_CARTONS, MAX_CARTON_TYPES, MAX_DIAGNOSTICS, MAX_ITEMS, MAX_ORDERINGS, MAX_PLACEMENT_CHECKS,
    Candidate, Finding, GenerationResult, Item, Layout, PackConfig, PackingInput, SearchLimits, SearchStats,
)
from .validator import validate_candidate


class _Diagnostics:
    def __init__(self):
        self.findings: list[Finding] = []
        self._keys: set[tuple] = set()
        self.omitted = 0

    def add(self, issue: Finding) -> None:
        key = (issue.code, issue.carton_sku, issue.item_id, issue.message)
        if key in self._keys:
            return
        self._keys.add(key)
        if len(self.findings) == MAX_DIAGNOSTICS:
            self.omitted += 1
        else:
            self.findings.append(issue)


@dataclass(frozen=True, slots=True)
class _Trial:
    items: tuple[Item, ...]
    cartons: tuple[Carton, ...]
    sweep: Sweep
    carton_limit: int
    split: bool


def _ordered_items(items: tuple[Item, ...]) -> tuple[tuple[Item, ...], ...]:
    ordered: dict[tuple[str, ...], tuple[Item, ...]] = {}

    def by_volume(item: Item) -> int:
        return -volume(item.dimensions_mm)

    for key in (
        by_volume,
        lambda item: (-max(item.dimensions_mm), by_volume(item)),
        lambda item: (-item.product.mass_g, by_volume(item)),
        lambda item: (
            item.product.fragile or not item.product.stackable or bool(item.product.clearance_mm)
            or not item.product.max_top_load_g, by_volume(item),
        ),
    ):
        order = tuple(sorted(items, key=key))
        ordered.setdefault(tuple(item.instance_id for item in order), order)
    return tuple(ordered.values())


def _cost(carton: Carton) -> int:
    return carton.unit_cost_minor + carton.preparation_cost_minor


def _size_key(carton: Carton) -> tuple:
    return volume(inside_dimensions(carton)), _cost(carton), carton.sku


def _shortlist(
    inputs: PackingInput, diagnostics: _Diagnostics,
) -> tuple[tuple[Carton, ...], dict[str, frozenset[str]], int, bool]:
    eligible = 0
    fits_by_carton = {}
    by_product = {item.product.sku: item for item in inputs.items}
    total_mass = sum(item.product.mass_g for item in inputs.items)
    usable = []
    for carton in inputs.cartons:
        exclusion = carton_exclusion(carton)
        if exclusion:
            diagnostics.add(exclusion)
            continue
        eligible += 1
        fits = set()
        for sku, item in by_product.items():
            issue = individual_fit_issue(item, carton)
            if issue:
                diagnostics.add(issue)
            else:
                fits.add(sku)
        if not fits:
            continue
        if total_mass > carton.max_payload_g:
            diagnostics.add(Finding(
                "order_payload",
                f"All products total {total_mass} g, above the single-carton payload of {carton.max_payload_g} g.",
                carton.sku,
            ))
        fits_by_carton[carton.sku] = frozenset(fits)
        usable.append(carton)

    usable.sort(key=_size_key)
    # Retain the smallest available option for each product before adding broad-fit alternatives.
    kept = {}
    for sku in by_product:
        first = next((carton for carton in usable if sku in fits_by_carton[carton.sku]), None)
        if first:
            kept[first.sku] = first
        else:
            diagnostics.add(Finding("no_eligible_carton_for_item", f"No eligible carton fits {sku}.", item_id=by_product[sku].instance_id))
    broad_fit = sorted(usable, key=lambda carton: (-len(fits_by_carton[carton.sku]), _size_key(carton)))
    for carton in broad_fit:
        if len(kept) == MAX_CARTON_TYPES:
            break
        kept[carton.sku] = carton
    return tuple(sorted(kept.values(), key=_size_key)), fits_by_carton, eligible, len(usable) > len(kept)


def _trials(
    orders: tuple[tuple[Item, ...], ...], cartons: tuple[Carton, ...],
    fits_by_carton: dict[str, frozenset[str]], config: PackConfig,
) -> Iterator[_Trial]:
    if not cartons or not orders:
        return
    types = {item.product.sku for item in orders[0]}
    total_mass = sum(item.product.mass_g for item in orders[0])
    single = [
        carton for carton in cartons
        if types <= fits_by_carton[carton.sku] and total_mass <= carton.max_payload_g
    ]
    policies = (
        (cartons, "yx"),
        (tuple(sorted(cartons, key=lambda carton: (_cost(carton), _size_key(carton)))), "xy"),
        (tuple(sorted(cartons, key=lambda carton: (-volume(inside_dimensions(carton)), _cost(carton), carton.sku))), "yx"),
    )
    seen = set()
    distinct_policies = []
    for priority, sweep in policies:
        key = (tuple(carton.sku for carton in priority), sweep)
        if key not in seen:
            seen.add(key)
            distinct_policies.append((priority, sweep))

    for items in orders:
        for carton in single:
            for sweep in ("yx", "xy"):
                yield _Trial(items, (carton,), sweep, 1, False)
        if len(items) > 1:
            for priority, sweep in distinct_policies:
                yield _Trial(items, priority, sweep, config.max_cartons_per_candidate, True)


def _pack(
    order_id: str, trial: _Trial, fits_by_carton: dict[str, frozenset[str]], budget: CheckBudget,
) -> Layout | Finding:
    bins: list[PackingBin] = []
    usage: Counter[str] = Counter()
    for item in trial.items:
        if any(bin_.add(item, trial.sweep, budget) for bin_ in bins):
            continue
        matching = [
            carton for carton in trial.cartons if item.product.sku in fits_by_carton[carton.sku]
        ]
        next_carton = next((
            carton for carton in matching
            if usage[carton.sku] < carton.stock and (not carton.individual_asset or usage[carton.sku] == 0)
        ), None)
        if next_carton is not None and len(bins) < trial.carton_limit:
            new_bin = PackingBin(next_carton, f"box-{len(bins) + 1:02d}")
            if new_bin.add(item, trial.sweep, budget):
                bins.append(new_bin)
                usage[next_carton.sku] += 1
                continue
        if not trial.split:
            code = "no_supported_placement"
            message = "This trial found no free placement with the required clearance and conservative support."
        elif next_carton is not None and len(bins) >= trial.carton_limit:
            code = "carton_limit"
            message = f"This trial reached its {trial.carton_limit}-carton limit before finding a supported placement."
        elif matching:
            code = "stock_exhausted"
            message = "This trial had no remaining carton stock that fits the item after checking existing placements."
        else:
            code = "no_eligible_carton_for_item"
            message = f"No carton in the current shortlist fits {item.product.sku}."
        return Finding(code, message, trial.cartons[0].sku if not trial.split else None, item_id=item.instance_id)
    return Layout(order_id, tuple(bin_.snapshot() for bin_ in bins))


def _signature(layout: Layout) -> tuple:
    return tuple(sorted(
        (packed.carton.sku, tuple(sorted(
            (placement.product_sku, placement.envelope_origin_mm, placement.oriented_dimensions_mm,
             placement.envelope_dimensions_mm)
            for placement in packed.placements
        )))
        for packed in layout.cartons
    ))


def _prioritize(candidates: list[Candidate]) -> list[Candidate]:
    ranked = sorted(candidates, key=lambda candidate: (
        candidate.metrics.carton_count, candidate.metrics.declared_packaging_cost_minor,
        candidate.metrics.internal_volume_mm3, candidate.candidate_id,
    ))
    usage_signatures = set()
    distinct = []
    other = []
    for candidate in ranked:
        signature = candidate.carton_usage
        if signature in usage_signatures:
            other.append(candidate)
        else:
            usage_signatures.add(signature)
            distinct.append(candidate)
    return distinct + other


def generate_candidates(inputs: PackingInput, config: PackConfig | None = None) -> GenerationResult:
    config = config if config is not None else PackConfig()
    started = perf_counter_ns()
    diagnostics = _Diagnostics()
    cartons, fits, eligible, shortlist_truncated = _shortlist(inputs, diagnostics)
    orders = _ordered_items(inputs.items)
    budget = CheckBudget()
    truncation = ["carton_shortlist"] if shortlist_truncated else []
    if config.max_cartons_per_candidate < len(inputs.items):
        truncation.append("cartons_per_candidate_limit")
    counts: Counter[str] = Counter()
    signatures = set()
    candidates = []
    for trial in _trials(orders, cartons, fits, config):
        counts["trials"] += 1
        try:
            layout = _pack(inputs.order_id, trial, fits, budget)
        except SearchLimitReached:
            counts["interrupted"] += 1
            truncation.append("placement_check_budget")
            break
        if isinstance(layout, Finding):
            counts["incomplete"] += 1
            diagnostics.add(layout)
            continue

        counts["complete"] += 1
        validation = validate_candidate(inputs, layout)
        if not validation.valid:
            counts["rejected"] += 1
            for issue in validation.issues:
                diagnostics.add(Finding(
                    "validation_" + issue.code, issue.message, issue.carton_sku, issue.carton_instance_id, issue.item_id,
                ))
            continue
        counts["feasible"] += 1

        signature = _signature(layout)
        if signature in signatures:
            counts["equivalent"] += 1
            continue
        signatures.add(signature)
        fingerprint = json.dumps((inputs.order_id, signature), separators=(",", ":"))
        candidate_id = "pack-" + sha256(fingerprint.encode("utf-8")).hexdigest()[:24]
        usage, metrics = measure_candidate(inputs, layout)
        candidates.append(Candidate(
            candidate_id, layout, usage, metrics, validation, explain_candidate(layout, validation),
        ))

    total = len(candidates)
    returned = tuple(_prioritize(candidates)[:config.max_candidates])
    if total > len(returned):
        truncation.append("candidate_limit")
    if not returned:
        # This high-level outcome stays visible even when specific diagnostics fill the response limit.
        diagnostics.findings.insert(0, Finding(
            "heuristic_no_candidate", "The bounded search found no complete validated layout. Other arrangements may exist.",
        ))
        if len(diagnostics.findings) > MAX_DIAGNOSTICS:
            diagnostics.findings.pop()
            diagnostics.omitted += 1
    return GenerationResult(
        order_id=inputs.order_id, status="candidates_found" if returned else "no_candidate_found", advisory=True,
        limits=SearchLimits(
            MAX_ITEMS, MAX_CATALOGUE_CARTONS, MAX_CARTON_TYPES, MAX_ORDERINGS, MAX_PLACEMENT_CHECKS,
            config.max_candidates, config.max_cartons_per_candidate,
        ),
        statistics=SearchStats(
            carton_records=len(inputs.cartons), eligible_carton_types=eligible, considered_carton_types=len(cartons),
            item_orderings=len(orders), trials_started=counts["trials"], incomplete_trials=counts["incomplete"],
            interrupted_trials=counts["interrupted"], complete_layouts=counts["complete"],
            feasible_layouts=counts["feasible"], rejected_layouts=counts["rejected"], equivalent_layouts=counts["equivalent"],
            unique_candidates=total, returned_candidates=len(returned), omitted_candidates=total - len(returned),
            placement_checks=budget.checks, elapsed_ms=round((perf_counter_ns() - started) / 1_000_000, 3),
        ),
        truncation_reasons=tuple(truncation), diagnostics=tuple(diagnostics.findings),
        diagnostics_omitted=diagnostics.omitted, candidates=returned,
    )
