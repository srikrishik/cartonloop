from dataclasses import replace
from decimal import Decimal
from itertools import combinations
from uuid import UUID
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from backend.app.cli import SHOWCASE_FIXTURES, seed_demo
from backend.app.database import Database
from backend.app.main import create_app
from backend.app.packing.carton_design import _dieline
from backend.app.packing.models import PackConfig
from backend.app.packing.validator import validate_candidate
from backend.app.planning.fixtures import contention_fixture
from backend.app.planning.history import get_run, save_run
from backend.app.planning.selected import assigned_candidates
from backend.app.planning.service import plan_snapshot
from backend.app.planning.snapshot import packing_inputs
from backend.app.settings import Settings

ORDER_IDS = [f"SHOW-{index:03}" for index in range(1, 5)]
SVG = {"s": "http://www.w3.org/2000/svg"}


@pytest.fixture(scope="module")
def showcase(tmp_path_factory):
    path = tmp_path_factory.mktemp("showcase") / "showcase.sqlite3"
    database = Database(path)
    assert tuple(seed_demo(database, SHOWCASE_FIXTURES).values()) == (4, 4, 4)
    assert sum(seed_demo(database, SHOWCASE_FIXTURES).values()) == 0
    with TestClient(create_app(Settings(db_path=path))) as client:
        reply = client.post("/api/planning/benchmark", json={
            "order_ids": ORDER_IDS, "mode": "cost-first", "stage_time_limit_ms": 5000,
        })
        assert reply.status_code == 201, reply.text
        run = get_run(database, UUID(reply.json()["run_id"]))
        yield client, run


def test_showcase_benchmark_matches_coverage_and_revalidates_all_layouts(showcase):
    client, run = showcase
    inputs = packing_inputs(run.snapshot)
    for plan, cost, material in zip(run.plans, (7000, 6600, 5100), (644, 540, 426), strict=True):
        assert (plan.metrics.assigned_orders, plan.metrics.assigned_items) == (4, 7)
        assert (plan.metrics.totals.packaging_cost_minor, plan.metrics.totals.known_new_material_mass_g) == (cost, material)
        assert plan.metrics.independent_validator_violations == plan.metrics.aggregate_inventory_violations == 0
        assert all(row.remaining >= 0 for row in plan.inventory_usage)
        assert all(row.allocated == 0 for row in plan.inventory_usage if row.sku == "SHOW-HOLD")
        for order_id, candidate in assigned_candidates(run, plan).items():
            assert validate_candidate(inputs[order_id], candidate.layout).valid
    global_plan = run.plans[-1]
    assert global_plan.solver.fulfillment.status == global_plan.solver.objective.status == "OPTIMAL"
    assert [(item.reference_strategy, item.matched_cost_savings_minor) for item in run.comparisons] == [
        ("conventional", 1900), ("independent", 1500),
    ]
    assigned = assigned_candidates(run, global_plan)
    assert assigned["SHOW-001"].layout.cartons[0].carton.sku == "SHOW-COMPACT"
    assert any(assigned[order].layout.cartons[0].carton.sku == "SHOW-REC-01" for order in ORDER_IDS[2:])
    (packed,) = assigned["SHOW-001"].layout.cartons
    assert len(packed.placements) == 3
    assert {item.product_sku for item in packed.placements} == {"SHOW-TEA", "SHOW-JAM", "SHOW-SOAP"}
    jam = next(item for item in packed.placements if item.product_sku == "SHOW-JAM")
    assert jam.clearance_mm == 5 and jam.rotation in {"LWH", "WLH"}
    assert all(product == origin + 5 for product, origin in zip(jam.product_origin_mm, jam.envelope_origin_mm, strict=True))
    boxes = [(item.envelope_origin_mm, tuple(map(sum, zip(item.envelope_origin_mm, item.envelope_dimensions_mm))))
             for item in packed.placements]
    for low, high in boxes:
        assert all(0 <= start < end <= limit for start, end, limit in zip(low, high, (190, 125, 94), strict=True))
    for (low, high), (other_low, other_high) in combinations(boxes, 2):
        assert any(a >= d or c >= b for a, b, c, d in zip(low, high, other_low, other_high, strict=True))
    saved = client.get(f"/api/planning/runs/{run.run_id}").json()
    order = next(order for order in saved["pool"]["orders"] if order["order_id"] == "SHOW-001")
    selected = next(candidate for candidate in order["candidates"] if candidate["candidate_id"] == assigned["SHOW-001"].candidate_id)
    assert selected["layout"]["cartons"][0]["placements"][0]["product_origin_mm"] == list(packed.placements[0].product_origin_mm)


def design_body(run):
    return {"run_id": str(run.run_id), "order_id": "SHOW-001", "board_mm": 3}


def test_carton_envelope_and_svg_preserve_layout_and_stock(showcase):
    client, run = showcase
    packed = assigned_candidates(run, run.plans[-1])["SHOW-001"].layout.cartons[0]
    bounds = [
        max(item.envelope_origin_mm[axis] + item.envelope_dimensions_mm[axis] for item in packed.placements)
        for axis in range(3)
    ]
    before = client.get("/api/usage").json(), client.get("/api/cartons").json()
    response = client.post("/api/packing/carton-design", json={**design_body(run), "extra_mm": [3, 4, 5]})
    assert response.status_code == 200, response.text
    design = response.json()
    assert design["internal_mm"] == [a + b for a, b in zip(bounds, (3, 4, 5), strict=True)]
    assert design["internal_volume_mm3"] == design["internal_mm"][0] * design["internal_mm"][1] * design["internal_mm"][2]
    assert 0 < design["utilization_percent"] <= 100
    assert [entry["product_origin_mm"] for entry in design["placements"]] == [list(item.product_origin_mm) for item in packed.placements]
    assert any("upright" in item["message"].lower() for item in design["warnings"])
    svg = ElementTree.fromstring(design["svg"])
    assert f'Internal {" × ".join(map(str, design["internal_mm"]))} mm' in "".join(svg.itertext())
    assert svg.find("s:g/s:polygon[@id='cut-lines']", SVG) is not None
    assert svg.find("s:g/s:g[@id='fold-lines']", SVG).get("stroke-dasharray")
    assert (client.get("/api/usage").json(), client.get("/api/cartons").json()) == before


@pytest.mark.parametrize("override", [
    {"board_mm": 0}, {"board_mm": 3.5}, {"extra_mm": [-1, 0, 0]}, {"extra_mm": [1, 0]},
    {"carton_index": 1}, {"order_id": "MISSING"},
])
def test_carton_design_rejects_invalid_or_unavailable_input(showcase, override):
    client, run = showcase
    response = client.post("/api/packing/carton-design", json={**design_body(run), **override})
    assert response.status_code == 422


def test_dieline_flaps_use_the_shorter_panel_pitch():
    svg = ElementTree.fromstring(_dieline((15, 30, 20), 3))
    assert "flap depth 9 mm" in "".join(svg.itertext())


def factor(kind, value):
    # Deliberately artificial arithmetic fixtures. No test factor is shipped in the estimator.
    return {
        "material": "Corrugated board", "kind": kind, "kg_co2e_per_kg": value,
        "source": "Synthetic arithmetic test", "year": 2024, "geography": "Test fixture only",
    }


def test_carbon_keeps_unavailable_recovery_separate_from_european_reference(showcase):
    client, run = showcase
    url = f"/api/planning/runs/{run.run_id}/carbon"
    initial = client.get(url).json()
    assert initial["matched_order_ids"] == ORDER_IDS and initial["matched_items"] == 7
    assert initial["conventional_kg_co2e"] is initial["optimized_kg_co2e"] is None
    result = client.post(url, json={"use_european_reference": True}).json()
    new, recovered = result["rows"]
    assert (new["conventional_mass_g"], new["optimized_mass_g"]) == (644, 426)
    assert (recovered["conventional_mass_g"], recovered["optimized_mass_g"]) == (0, 184)
    assert Decimal(result["conventional_kg_co2e"]) == Decimal("0.316204")
    assert Decimal(new["optimized_kg_co2e"]) == Decimal("0.209166")
    assert recovered["factor"] is result["optimized_kg_co2e"] is result["reduction_kg_co2e"] is None
    assert new["factor"]["year"] == 2021 and new["factor"]["source_url"].startswith("https://www.fefco.org/")


@pytest.mark.parametrize(("recovered", "after", "delta", "ratio"), [
    ("0.25", "0.472", "0.172", "26.7081"),
    ("2", "0.794", "-0.150", "-23.2919"),
])
def test_carbon_with_documented_factors(showcase, recovered, after, delta, ratio):
    client, run = showcase
    response = client.post(f"/api/planning/runs/{run.run_id}/carbon", json={
        "boundary": "Common synthetic stages", "factors": [factor("new", "1"), factor("recovered", recovered)],
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["boundary"] == "Common synthetic stages"
    assert [Decimal(data[field]) for field in (
        "conventional_kg_co2e", "optimized_kg_co2e", "reduction_kg_co2e", "reduction_percent",
    )] == list(map(Decimal, ("0.644", after, delta, ratio)))


@pytest.mark.parametrize("body", [
    {"factors": [factor("new", "1")]},
    {"boundary": "Shared", "factors": [factor("new", "0")]},
    {"boundary": "Shared", "factors": [factor("new", "NaN")]},
    {"boundary": "Shared", "factors": [factor("new", "1"), factor("new", "2")]},
    {"boundary": "Shared", "factors": [{**factor("new", "1"), "material": "Other material"}]},
    {"use_european_reference": True, "boundary": "Shared", "factors": [factor("new", "1")]},
])
def test_carbon_rejects_invalid_or_incompatible_factor_inputs(showcase, body):
    client, run = showcase
    assert client.post(f"/api/planning/runs/{run.run_id}/carbon", json=body).status_code == 422


def test_carbon_matches_orders_and_reports_missing_mass(tmp_path):
    path = tmp_path / "missing.sqlite3"
    database = Database(path)
    database.initialize()
    data = contention_fixture()
    new, recovered = data.cartons
    new = new.model_copy(update={
        "internal_length_mm": 90, "internal_width_mm": 60, "internal_height_mm": 60,
        "external_length_mm": 96, "external_width_mm": 66, "external_height_mm": 66,
    })
    recovered = recovered.model_copy(update={"internal_length_mm": 70, "internal_width_mm": 45, "internal_height_mm": 45})
    run = plan_snapshot(replace(data, cartons=(new, recovered)), "cost-first", PackConfig(), 5000, "benchmark")
    save_run(database, run)
    with TestClient(create_app(Settings(db_path=path))) as client:
        response = client.post(f"/api/planning/runs/{run.run_id}/carbon", json={
            "boundary": "Common synthetic stages", "factors": [factor("new", "1"), factor("recovered", "1")],
        })
        assert response.status_code == 200, response.text
        result = response.json()
    assert result["matched_order_ids"] == ["STOCK-01"]
    assert (result["conventional_assigned_orders"], result["optimized_assigned_orders"]) == (1, 2)
    assert result["rows"][0]["optimized_count"] == 0
    assert result["rows"][1]["optimized_count"] == 1
    assert result["rows"][1]["optimized_mass_g"] is result["optimized_kg_co2e"] is result["reduction_percent"] is None
