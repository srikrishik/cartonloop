from dataclasses import replace

import pytest

from backend.app.packing import candidates, engine
from backend.app.packing.candidates import generate_candidates
from backend.app.packing.inputs import make_input
from backend.app.packing.models import (
    MAX_CARTON_TYPES, Axes, Item, Layout, PackConfig, PackedCarton, Placement,
)
from backend.app.packing.orientations import allowed_orientations
from backend.app.packing.validator import validate_candidate
from backend.app.schemas import Carton, Order, OrderLine, Product


def product(sku="P", dimensions=(4, 3, 2), **changes):
    return Product(**({
        "sku": sku, "name": sku, "length_mm": dimensions[0], "width_mm": dimensions[1],
        "height_mm": dimensions[2], "mass_g": 10, "rotations": ["LWH"],
        "clearance_mm": 0, "fragile": False,
    } | changes))


def carton(sku="BOX", dimensions=(10, 10, 10), **changes):
    x, y, z = dimensions
    return Carton(**({
        "sku": sku, "name": sku, "internal_length_mm": x, "internal_width_mm": y, "internal_height_mm": z,
        "external_length_mm": x + 2, "external_width_mm": y + 2, "external_height_mm": z + 2,
        "tare_g": 50, "max_payload_g": 500, "material": "Board", "material_mass_g": 45,
        "unit_cost_minor": 100, "stock": 1, "kind": "new", "condition": "Good",
    } | changes))


def recovered(sku="REC", dimensions=(10, 10, 10), **changes):
    return carton(sku, dimensions, **({
        "kind": "recovered", "inspection": "passed", "approval": "approved",
        "individual_asset": True, "unit_cost_minor": 30, "preparation_cost_minor": 20,
    } | changes))


def packing_input(*entries, cartons):
    return make_input(
        Order(order_id="ORDER-1", lines=[
            OrderLine(product_sku=item.sku, quantity=quantity) for item, quantity in entries
        ]),
        {item.sku: item for item, _ in entries},
        cartons,
    )


def manual(item: Item, point: Axes, *, base: str | None = None) -> Placement:
    x, y, z = item.dimensions_mm
    i, j, k = point
    pad = item.product.clearance_mm
    return Placement(
        item.instance_id, item.product.sku, "LWH", (x, y, z), (x, y, z), pad, point,
        (x + 2 * pad, y + 2 * pad, z + 2 * pad), (i + pad, j + pad, k + pad),
        item.product.mass_g, base,
    )


def layout(box, *placements):
    return Layout("ORDER-1", (PackedCarton("box-01", box, placements),))


def issue_codes(report):
    return {finding.code for finding in report.issues}


def diagnostic_codes(result):
    return {finding.code for finding in result.diagnostics}


def assert_all_valid(inputs, result):
    for candidate in result.candidates:
        assert candidate.validation.valid
        assert validate_candidate(inputs, candidate.layout) == candidate.validation


def test_exact_fit_uses_inside_dimensions_and_separate_tare():
    box = carton(dimensions=(4, 3, 2), max_payload_g=10, tare_g=100)
    inputs = packing_input((product(), 1), cartons=[box])
    result = generate_candidates(inputs)
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    loaded = candidate.layout.cartons[0]
    assert loaded.carton.external_length_mm == 6
    assert loaded.placements == (manual(inputs.items[0], (0, 0, 0)),)
    assert candidate.metrics.total_product_mass_g == 10
    assert candidate.metrics.total_carton_tare_g == 100
    assert candidate.metrics.utilization_percent == 100
    assert candidate.metrics.unoccupied_product_volume_mm3 == 0
    assert result.statistics.equivalent_layouts > 0
    assert_all_valid(inputs, result)


def test_unrestricted_distinct_and_equal_dimension_rotations():
    rotations = ["LWH", "LHW", "WLH", "WHL", "HLW", "HWL"]
    all_distinct = allowed_orientations(Item("X:1", product(rotations=rotations)))
    assert len(all_distinct) == len({dims for _, dims in all_distinct}) == 6
    assert len(allowed_orientations(Item("X:1", product(dimensions=(4, 4, 2), rotations=rotations)))) == 3
    cube = Item("X:1", product(dimensions=(4, 4, 4), rotations=["HWL", "WLH"]))
    assert allowed_orientations(cube) == (("WLH", (4, 4, 4)),)


def test_fits_only_after_allowed_rotation_and_rejects_forbidden_upright_change():
    box = carton(dimensions=(2, 3, 4))
    allowed = packing_input((product(rotations=["LWH", "HWL"]), 1), cartons=[box])
    results = generate_candidates(allowed)
    placed = results.candidates[0].layout.cartons[0].placements[0]
    assert placed.rotation == "HWL"
    assert placed.original_dimensions_mm == (4, 3, 2)
    assert placed.oriented_dimensions_mm == (2, 3, 4)
    restricted = packing_input((product(rotations=["LWH", "WLH"]), 1), cartons=[box])
    result = generate_candidates(restricted)
    assert result.status == "no_candidate_found"
    assert {"rotation_forbidden", "heuristic_no_candidate"} <= diagnostic_codes(result)


def test_required_clearance_is_checked_against_internal_boundaries():
    padded = product(clearance_mm=1)
    small = carton("SMALL", (5, 5, 4))
    exact = carton("FIT", (6, 5, 4))
    inputs = packing_input((padded, 1), cartons=[small, exact])
    result = generate_candidates(inputs)
    assert {candidate.carton_usage[0].sku for candidate in result.candidates} == {"FIT"}
    candidate = result.candidates[0]
    placement = candidate.layout.cartons[0].placements[0]
    assert placement.product_origin_mm == (1, 1, 1)
    assert placement.envelope_dimensions_mm == (6, 5, 4)
    assert candidate.metrics.padded_envelope_volume_mm3 == 120
    assert candidate.metrics.occupied_product_volume_mm3 == 24
    assert candidate.metrics.unoccupied_product_volume_mm3 == 96
    assert candidate.metrics.utilization_percent == 20
    assert "clearance" in diagnostic_codes(result)
    assert_all_valid(inputs, result)


def test_place_different_products_and_expanded_instances_in_alternative_cartons():
    p = product("P", (2, 2, 2))
    q = product("Q", (3, 2, 2))
    boxes = [carton("SMALL", (7, 2, 2)), carton("LARGE", (8, 3, 2))]
    inputs = packing_input((q, 1), (p, 2), cartons=boxes)
    result = generate_candidates(inputs)
    choices = {entry.layout.cartons[0].carton.sku for entry in result.candidates if entry.metrics.carton_count == 1}
    assert choices == {"SMALL", "LARGE"}
    for candidate in result.candidates:
        assert sorted(p.item_id for box in candidate.layout.cartons for p in box.placements) == ["P:1", "P:2", "Q:1"]
    assert_all_valid(inputs, result)


def test_rotation_tie_break_yields_multiple_arrangements_for_one_carton_type():
    p = product("P", (5, 3, 2), rotations=["LWH", "WLH"])
    inputs = packing_input((p, 1), cartons=[carton(dimensions=(5, 5, 2))])
    result = generate_candidates(inputs)
    assert len(result.candidates) == 2
    assert {choice.layout.cartons[0].placements[0].rotation for choice in result.candidates} == {"LWH", "WLH"}


def test_only_multi_carton_candidates_can_meet_geometry_and_payload():
    p = product(dimensions=(5, 5, 5), mass_g=100)
    new = carton("NEW", (5, 5, 5), max_payload_g=100)
    used = recovered("REC", (5, 5, 5), max_payload_g=100, material_mass_g=None)
    inputs = packing_input((p, 2), cartons=[new, used])
    result = generate_candidates(inputs)
    assert result.candidates
    for candidate in result.candidates:
        assert [(use.sku, use.quantity) for use in candidate.carton_usage] == [("NEW", 1), ("REC", 1)]
        assert candidate.metrics.total_product_mass_g == 200
        assert candidate.metrics.carton_unit_cost_total_minor == 130
        assert candidate.metrics.preparation_cost_total_minor == 20
        assert candidate.metrics.declared_packaging_cost_minor == 150
        assert candidate.metrics.new_carton_count == candidate.metrics.recovered_carton_count == 1
        assert candidate.metrics.known_new_carton_material_mass_g == 45
    assert "order_payload" in diagnostic_codes(result)
    assert_all_valid(inputs, result)


@pytest.mark.parametrize(("source", "stock"), [("new", 1), ("recovered", 1), ("new", 0)])
def test_insufficient_stock_returns_no_complete_layout(source, stock):
    box = carton(dimensions=(4, 3, 2), stock=stock) if source == "new" else recovered(dimensions=(4, 3, 2))
    inputs = packing_input((product(), 2), cartons=[box])
    result = generate_candidates(inputs)
    assert not result.candidates
    assert ("stock_exhausted" if stock else "no_stock") in diagnostic_codes(result)
    assert "heuristic_no_candidate" in diagnostic_codes(result)


def test_multi_carton_repeats_a_stocked_new_type_but_observes_request_limit():
    inputs = packing_input((product(), 3), cartons=[carton(dimensions=(4, 3, 2), stock=3)])
    limited = generate_candidates(inputs, PackConfig(max_cartons_per_candidate=2))
    assert not limited.candidates and "carton_limit" in diagnostic_codes(limited)
    assert "cartons_per_candidate_limit" in limited.truncation_reasons
    successes = generate_candidates(inputs)
    assert successes.candidates[0].carton_usage[0].quantity == 3
    assert successes.candidates[0].metrics.carton_count == 3


def test_recovered_eligibility_and_manual_review():
    p = product(handling_notes="Verify upright label and seals")
    options = [
        recovered("REJECTED", inspection="failed", approval="rejected"),
        recovered("PENDING", approval="pending"),
        recovered("UNINSPECTED", inspection="uninspected", approval="pending"),
        recovered("APPROVED", compatibility_notes="Only use with dry contents"),
        carton("FAILED", inspection="failed"),
    ]
    inputs = packing_input((p, 1), cartons=options)
    result = generate_candidates(inputs)
    assert [choice.carton_usage[0].sku for choice in result.candidates] == ["APPROVED"]
    validation = result.candidates[0].validation
    assert validation.manual_review_required
    assert {warning.code for warning in validation.warnings} == {"manual_carton_review", "manual_product_review"}
    assert {"carton_rejected", "recovered_not_approved", "carton_inspection_failed"} <= diagnostic_codes(result)


def test_material_mass_is_null_if_any_used_new_mass_is_unknown_and_zero_for_recovered_only():
    for box, expected in [(carton(material_mass_g=None), None), (recovered(material_mass_g=None), 0)]:
        result = generate_candidates(packing_input((product(), 1), cartons=[box]))
        assert result.candidates[0].metrics.known_new_carton_material_mass_g == expected


@pytest.mark.parametrize("settings", [
    {"fragile": True, "stackable": True, "max_top_load_g": 100},
    {"stackable": False},
    {"stackable": True, "max_top_load_g": None},
    {"stackable": True, "max_top_load_g": 5},
])
def test_engine_rejects_unusable_stack_bases(settings):
    base = product("BASE", (5, 5, 4), **settings)
    top = product("TOP", (4, 4, 4))
    box = carton(dimensions=(5, 5, 8))
    result = generate_candidates(packing_input((base, 1), (top, 1), cartons=[box]))
    assert not result.candidates
    assert "no_supported_placement" in diagnostic_codes(result)


def test_engine_emits_safe_cumulative_stack_and_rejects_a_smaller_rating():
    bottom = product("BASE", (5, 5, 4), stackable=True, max_top_load_g=20)
    middle = product("MID", (4, 4, 4), stackable=True, max_top_load_g=10)
    top = product("TOP", (3, 3, 4))
    box = carton(dimensions=(5, 5, 12))
    inputs = packing_input((bottom, 1), (middle, 1), (top, 1), cartons=[box])
    result = generate_candidates(inputs)
    assert result.candidates
    records = result.candidates[0].layout.cartons[0].placements
    assert [(p.item_id, p.supported_by, p.envelope_origin_mm[2]) for p in records] == [
        ("BASE:1", None, 0), ("MID:1", "BASE:1", 4), ("TOP:1", "MID:1", 8),
    ]
    assert_all_valid(inputs, result)
    weak = bottom.model_copy(update={"max_top_load_g": 19})
    assert not generate_candidates(packing_input((weak, 1), (middle, 1), (top, 1), cartons=[box])).candidates


def test_bounded_catalogue_and_output_keep_diverse_usage_and_repeat_exactly():
    boxes = [carton(f"C{i:02d}", (10, 10, 10), unit_cost_minor=i) for i in range(30)]
    p = product(rotations=["LWH", "WLH"])
    inputs = packing_input((p, 1), cartons=boxes)
    first = generate_candidates(inputs, PackConfig(max_candidates=3))
    second = generate_candidates(inputs, PackConfig(max_candidates=3))
    assert first.candidates == second.candidates
    assert replace(first.statistics, elapsed_ms=0) == replace(second.statistics, elapsed_ms=0)
    assert first.statistics.considered_carton_types == MAX_CARTON_TYPES
    assert first.statistics.trials_started == 48
    assert first.statistics.returned_candidates == 3
    assert first.statistics.unique_candidates == 48
    assert len({candidate.carton_usage for candidate in first.candidates}) == 3
    assert set(first.truncation_reasons) == {"carton_shortlist", "candidate_limit"}
    assert_all_valid(inputs, first)


def test_operation_budget_stops_before_exposing_partial_trial(monkeypatch):
    monkeypatch.setattr(engine, "MAX_PLACEMENT_CHECKS", 1)
    inputs = packing_input((product(), 2), cartons=[carton()])
    result = generate_candidates(inputs)
    assert result.statistics.placement_checks == 1
    assert result.statistics.interrupted_trials == 1
    assert result.statistics.complete_layouts == 0
    assert "placement_check_budget" in result.truncation_reasons
    assert not result.candidates


@pytest.mark.parametrize(("dimensions", "stock", "expected_boxes"), [
    ((20, 2, 2), 1, 1), ((4, 2, 2), 5, 5), ((2, 2, 2), 9, None),
])
def test_ten_item_orders_with_single_split_and_shortage(dimensions, stock, expected_boxes):
    inputs = packing_input((product(dimensions=(2, 2, 2)), 10), cartons=[carton(dimensions=dimensions, stock=stock)])
    result = generate_candidates(inputs)
    print(
        f"10 items, carton {dimensions}, stock {stock}: "
        f"{result.statistics.trials_started} trials, {result.statistics.returned_candidates} candidates, "
        f"{result.statistics.rejected_layouts} validator rejections, {result.statistics.elapsed_ms:.3f} ms"
    )
    assert result.statistics.placement_checks <= result.limits.max_placement_checks
    if expected_boxes is None:
        assert result.status == "no_candidate_found"
        assert "stock_exhausted" in diagnostic_codes(result)
    else:
        assert result.candidates[0].metrics.carton_count == expected_boxes
        assert sum(len(box.placements) for box in result.candidates[0].layout.cartons) == 10
        assert_all_valid(inputs, result)


def test_candidate_gate_drops_a_corrupt_complete_layout(monkeypatch):
    box = carton()
    inputs = packing_input((product(), 1), cartons=[box])
    invalid = layout(box, manual(inputs.items[0], (100, 0, 0)))
    monkeypatch.setattr(candidates, "_pack", lambda *_: invalid)
    result = generate_candidates(inputs)
    assert result.statistics.complete_layouts == result.statistics.rejected_layouts > 0
    assert result.statistics.feasible_layouts == 0
    assert not result.candidates
    assert "validation_bounds" in diagnostic_codes(result)


@pytest.mark.parametrize(("changes", "code"), [
    ({"oriented_dimensions_mm": (4, 2, 3)}, "oriented_dimensions"),
    ({"original_dimensions_mm": (0, 3, 2)}, "original_dimensions"),
    ({"oriented_dimensions_mm": (4.0, 3, 2)}, "oriented_dimensions"),
    ({"product_sku": "OTHER"}, "item_metadata"),
    ({"mass_g": 1}, "item_metadata"),
    ({"clearance_mm": 0, "envelope_dimensions_mm": (4, 3, 2)}, "clearance_geometry"),
    ({"product_origin_mm": (0, 0, 0)}, "product_origin"),
    ({"envelope_origin_mm": (-1, 0, 0)}, "coordinates"),
    ({"envelope_origin_mm": (0.0, 0, 0)}, "coordinates"),
    ({"envelope_origin_mm": (5, 0, 0), "product_origin_mm": (6, 1, 1)}, "bounds"),
    ({"supported_by": "OTHER:1"}, "floor_support"),
])
def test_validator_recalculates_model_geometry_and_metadata(changes, code):
    box = carton()
    inputs = packing_input((product(clearance_mm=1), 1), cartons=[box])
    valid = manual(inputs.items[0], (0, 0, 0))
    assert validate_candidate(inputs, layout(box, valid)).valid
    report = validate_candidate(inputs, layout(box, replace(valid, **changes)))
    assert not report.valid
    assert code in issue_codes(report)


def test_validator_rejects_forbidden_rotation_even_when_dimensions_match():
    box = carton()
    inputs = packing_input((product(dimensions=(3, 3, 3), rotations=["WLH"]), 1), cartons=[box])
    wrongly_rotated = manual(inputs.items[0], (0, 0, 0))
    assert "rotation_forbidden" in issue_codes(validate_candidate(inputs, layout(box, wrongly_rotated)))
    allowed = replace(wrongly_rotated, rotation="WLH")
    assert validate_candidate(inputs, layout(box, allowed)).valid


def test_validator_detects_overlap_of_clearance_even_if_products_are_disjoint():
    box = carton()
    inputs = packing_input((product(dimensions=(2, 2, 2), clearance_mm=1), 2), cartons=[box])
    first, second = inputs.items
    left = manual(first, (0, 0, 0))
    clashing = manual(second, (3, 0, 0))
    assert "overlap" in issue_codes(validate_candidate(inputs, layout(box, left, clashing)))
    touching = manual(second, (4, 0, 0))
    assert validate_candidate(inputs, layout(box, left, touching)).valid


def test_validator_rejects_missing_extra_and_duplicate_items_across_cartons():
    box = carton(stock=2)
    inputs = packing_input((product(), 2), cartons=[box])
    first, second = (manual(item, (0, 0, 0)) for item in inputs.items)
    correct = Layout("ORDER-1", (
        PackedCarton("box-01", box, (first,)),
        PackedCarton("box-02", box, (second,)),
    ))
    assert validate_candidate(inputs, correct).valid
    extra = replace(second, item_id="UNKNOWN:9")
    bad = replace(correct, cartons=(correct.cartons[0], replace(correct.cartons[1], placements=(first, extra))))
    assert {"missing_item", "unknown_item", "duplicate_item"} <= issue_codes(validate_candidate(inputs, bad))


def test_validator_checks_payload_and_authoritative_carton_snapshot():
    box = carton(max_payload_g=15)
    padded = product(mass_g=10)
    inputs = packing_input((padded, 2), cartons=[box])
    packed = layout(box.model_copy(update={"max_payload_g": 10000}), *(
        replace(manual(item, (index * 4, 0, 0)), mass_g=1) for index, item in enumerate(inputs.items)
    ))
    report = validate_candidate(inputs, packed)
    assert {"payload", "carton_metadata", "item_metadata"} <= issue_codes(report)


@pytest.mark.parametrize(("changes", "expected"), [
    ({"approval": "rejected"}, "carton_rejected"),
    ({"approval": "pending"}, "recovered_not_approved"),
    ({"approval": "pending", "inspection": "uninspected"}, "recovered_not_approved"),
    ({"stock": 0}, "no_stock"),
])
def test_validator_independently_rejects_ineligible_recovered_cartons(changes, expected):
    box = recovered(**changes)
    inputs = packing_input((product(), 1), cartons=[box])
    assert expected in issue_codes(validate_candidate(inputs, layout(box, manual(inputs.items[0], (0, 0, 0)))))


def test_validator_rejects_duplicate_recovered_asset_and_stock_overuse():
    asset = recovered()
    inputs = packing_input((product(), 2), cartons=[asset])
    invalid = Layout("ORDER-1", tuple(
        PackedCarton("same-carton-id", asset, (manual(item, (0, 0, 0)),)) for item in inputs.items
    ))
    assert {"duplicate_asset", "stock", "carton_instance_identity"} == issue_codes(validate_candidate(inputs, invalid))


def test_validator_checks_order_identity_empty_and_unknown_cartons():
    box = carton()
    inputs = packing_input((product(), 1), cartons=[box])
    invalid = replace(layout(carton("ABSENT"), manual(inputs.items[0], (0, 0, 0))), order_id="OTHER")
    assert {"wrong_order", "unknown_carton", "missing_item"} <= issue_codes(validate_candidate(inputs, invalid))
    assert "empty_carton" in issue_codes(validate_candidate(inputs, layout(box)))
    assert "no_cartons" in issue_codes(validate_candidate(inputs, Layout("ORDER-1", ())))


@pytest.mark.parametrize(("settings", "expected"), [
    ({"fragile": True, "stackable": True, "max_top_load_g": 50}, "fragile_support"),
    ({"stackable": False}, "nonstackable_support"),
    ({"stackable": True}, "unknown_top_load"),
    ({"stackable": True, "max_top_load_g": 9}, "top_load"),
    ({"stackable": True, "max_top_load_g": 50, "clearance_mm": 1}, "padded_stack"),
])
def test_validator_independently_checks_stack_base_restrictions(settings, expected):
    box = carton(dimensions=(10, 10, 10))
    base = product("BASE", (5, 5, 4), **settings)
    top = product("TOP", (4, 4, 4))
    inputs = packing_input((base, 1), (top, 1), cartons=[box])
    bottom = manual(inputs.items[0], (0, 0, 0))
    upper = manual(inputs.items[1], (0, 0, bottom.envelope_dimensions_mm[2]), base=bottom.item_id)
    codes = issue_codes(validate_candidate(inputs, layout(box, bottom, upper)))
    assert expected in codes
    assert "unsupported" not in codes


def test_validator_rejects_padded_upper_item_even_on_known_support():
    box = carton()
    base = product("BASE", (6, 6, 4), stackable=True, max_top_load_g=50)
    top = product("TOP", (4, 4, 2), clearance_mm=1)
    inputs = packing_input((base, 1), (top, 1), cartons=[box])
    a, b = inputs.items
    invalid = layout(box, manual(a, (0, 0, 0)), manual(b, (0, 0, 4), base=a.instance_id))
    assert "padded_stack" in issue_codes(validate_candidate(inputs, invalid))


def test_validator_rejects_elevated_before_base_overhang_bridging_and_gaps():
    box = carton()
    base = product("BASE", (3, 4, 3), stackable=True, max_top_load_g=50)
    top = product("TOP", (4, 4, 2))
    inputs = packing_input((base, 2), (top, 1), cartons=[box])
    left, right, bridge = inputs.items
    low_a = manual(left, (0, 0, 0))
    low_b = manual(right, (3, 0, 0))
    across = manual(bridge, (0, 0, 3), base=left.instance_id)
    assert "unsupported" in issue_codes(validate_candidate(inputs, layout(box, low_a, low_b, across)))
    assert "unsupported" in issue_codes(validate_candidate(inputs, layout(box, across, low_a, low_b)))
    missing_base = manual(bridge, (0, 0, 4))
    assert "unsupported" in issue_codes(validate_candidate(inputs, layout(box, low_a, low_b, missing_base)))


def test_validator_independently_sums_multiple_descendants_per_base():
    box = carton(dimensions=(6, 6, 12))
    base = product("A", (6, 6, 4), stackable=True, max_top_load_g=19)
    mid = product("B", (4, 4, 4), stackable=True, max_top_load_g=10)
    top = product("C", (3, 3, 4))
    inputs = packing_input((base, 1), (mid, 1), (top, 1), cartons=[box])
    a, b, c = inputs.items
    arrangement = layout(
        box, manual(a, (0, 0, 0)), manual(b, (0, 0, 4), base=a.instance_id),
        manual(c, (0, 0, 8), base=b.instance_id),
    )
    report = validate_candidate(inputs, arrangement)
    assert [(issue.code, issue.item_id) for issue in report.issues] == [("top_load", "A:1")]
    assert "20 g" in report.issues[0].message
