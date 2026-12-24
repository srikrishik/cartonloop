from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.cli import seed_demo
from backend.app.database import SCHEMA, Database
from backend.app.main import create_app
from backend.app.settings import Settings

DEMO_IDS = [f"DEMO-{number:03}" for number in range(1, 5)]


@pytest.fixture
def demo_client(tmp_path):
    path = tmp_path / "planning.sqlite3"
    seed_demo(Database(path))
    with TestClient(create_app(Settings(path))) as client:
        yield client, path


def post(client, path, data):
    return client.post(f"/api/planning/{path}", json=data)


def test_batch_benchmark_history_regressions_and_live_catalogues(demo_client):
    api, path = demo_client
    original = {resource: api.get(f"/api/{resource}").json() for resource in ("products", "cartons", "orders")}
    response = post(api, "benchmark", {"order_ids": list(reversed(DEMO_IDS)), "mode": "cost-first"})
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["advisory"] and run["schema_version"] == 1
    assert [order["order_id"] for order in run["snapshot"]["orders"]] == DEMO_IDS
    assert [plan["strategy"] for plan in run["plans"]] == ["conventional", "independent", "global"]
    global_plan = run["plans"][-1]
    assert global_plan["metrics"]["assigned_orders"] == 4
    assert run["pool"]["candidate_count"] == 11
    assert global_plan["solver"]["fulfillment"]["status"] == "OPTIMAL"
    assert all(assignment["manual_review_required"] for assignment in global_plan["assignments"])
    assert all(assignment["warnings"] for assignment in global_plan["assignments"])
    candidates = {
        candidate["candidate_id"]: candidate for order in run["pool"]["orders"] for candidate in order["candidates"]
    }
    assert all(
        candidates[assignment["candidate_id"]]["layout"]["cartons"][0]["placements"]
        for assignment in global_plan["assignments"]
    )
    assert api.get(f"/api/planning/runs/{run['run_id']}").json() == run
    listing = api.get("/api/planning/runs?limit=1").json()
    assert [entry["run_id"] for entry in listing] == [run["run_id"]]
    assert listing[0]["global_assigned_orders"] == 4
    assert api.get("/api/planning/runs?limit=1&offset=1").json() == []
    assert api.get("/api/health").status_code == 200
    assert api.post("/api/packing/candidates", json={"order_id": "DEMO-004"}).json()["candidates"]
    for resource, contents in original.items():
        assert api.get(f"/api/{resource}").json() == contents

    with TestClient(create_app(Settings(path))) as restarted:
        assert restarted.get(f"/api/planning/runs/{run['run_id']}").json() == run


def test_scenario_uses_immutable_history_and_preserves_live_catalogue(demo_client):
    api, _ = demo_client
    original = post(api, "optimize", {"order_ids": DEMO_IDS, "mode": "cost-first"}).json()
    assert original["plans"][0]["metrics"]["assigned_orders"] == 4
    saved_small = api.get("/api/cartons/DEMO-SMALL").json()
    assert api.put("/api/cartons/DEMO-SMALL", json={**saved_small, "stock": 0, "unit_cost_minor": 99999}).status_code == 200
    live_before = api.get("/api/cartons").json()
    order_before = api.get("/api/orders").json()
    scenario_response = post(api, "scenario", {
        "base_run_id": original["run_id"], "stock_overrides": [{"sku": "DEMO-REC-01", "stock": 0}],
    })
    assert scenario_response.status_code == 201, scenario_response.text
    scenario = scenario_response.json()
    assert scenario["parent_run_id"] == original["run_id"]
    assert scenario["kind"] == "scenario" and scenario["objective"]["mode"] == "cost-first"
    assert scenario["scenario"]["inventory_changes"] == [{
        "sku": "DEMO-REC-01", "original_stock": 1, "scenario_stock": 0,
    }]
    assert scenario["scenario"]["newly_unassigned_order_ids"] == ["DEMO-004"]
    assert scenario["scenario"]["comparison"]["coverage_delta_orders"] == -1
    assert scenario["scenario"]["comparison"]["matched_cost_savings_minor"] == 0
    assert scenario["scenario"]["original_totals"]["packaging_cost_minor"] == 5450
    assert scenario["scenario"]["scenario_totals"]["packaging_cost_minor"] == 4600
    stocks = {carton["sku"]: carton["stock"] for carton in scenario["snapshot"]["cartons"]}
    assert stocks["DEMO-SMALL"] == 3 and stocks["DEMO-REC-01"] == 0
    assert api.get("/api/cartons").json() == live_before
    assert api.get("/api/orders").json() == order_before
    assert api.get(f"/api/planning/runs/{original['run_id']}").json() == original
    assert api.get(f"/api/planning/runs/{scenario['run_id']}").json() == scenario


def test_scenario_can_apply_multiple_overrides_and_mode_change(demo_client):
    api, _ = demo_client
    original = post(api, "optimize", {"order_ids": DEMO_IDS}).json()
    response = post(api, "scenario", {
        "base_run_id": original["run_id"], "mode": "eco-first",
        "stock_overrides": [{"sku": "DEMO-REC-01", "stock": 0}, {"sku": "DEMO-SMALL", "stock": 1}],
    })
    assert response.status_code == 201, response.text
    revised = response.json()
    assert revised["objective"]["mode"] == "eco-first"
    assert revised["scenario"]["original_mode"] == "balanced"
    assert len(revised["scenario"]["inventory_changes"]) == 2
    assert any("changes the optimization mode" in warning for warning in revised["warnings"])


@pytest.mark.parametrize("body", [
    {"order_ids": []}, {"order_ids": ["DEMO-001", "DEMO-001"]}, {"order_ids": ["bad identifier"]},
    {"order_ids": [f"BATCH-{index}" for index in range(51)]},
    {"order_ids": ["DEMO-001"], "mode": "fast"},
    {"order_ids": ["DEMO-001"], "stage_time_limit_ms": 5001},
    {"order_ids": ["DEMO-001"], "stage_time_limit_ms": True},
    {"order_ids": ["DEMO-001"], "packing": {"max_candidates": 41}},
])
def test_bad_batch_requests_use_existing_api_error_format(demo_client, body):
    api, _ = demo_client
    response = post(api, "optimize", body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"]
    assert api.get("/api/planning/runs").json() == []


@pytest.mark.parametrize("overrides", [
    [], [{"sku": "NO-CARTON", "stock": 0}], [{"sku": "DEMO-REC-01", "stock": 2}],
    [{"sku": "DEMO-SMALL", "stock": -1}], [{"sku": "DEMO-SMALL", "stock": "1"}],
    [{"sku": "DEMO-SMALL", "stock": 1}, {"sku": "DEMO-SMALL", "stock": 2}],
])
def test_invalid_overrides_do_not_make_runs_or_change_inventory(demo_client, overrides):
    api, _ = demo_client
    original = post(api, "optimize", {"order_ids": ["DEMO-001"]}).json()
    before = api.get("/api/cartons").json()
    response = post(api, "scenario", {"base_run_id": original["run_id"], "stock_overrides": overrides})
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"].startswith("stock_overrides")
    assert api.get("/api/cartons").json() == before
    assert len(api.get("/api/planning/runs").json()) == 1


def test_unknown_orders_runs_oversized_orders_and_invalid_query_parameters(demo_client):
    api, _ = demo_client
    assert post(api, "optimize", {"order_ids": ["UNKNOWN"]}).status_code == 404
    assert api.get("/api/planning/runs/invalid").status_code == 422
    assert api.get(f"/api/planning/runs/{uuid4()}").status_code == 404
    assert post(api, "scenario", {
        "base_run_id": str(uuid4()), "stock_overrides": [{"sku": "DEMO-REC-01", "stock": 0}],
    }).status_code == 404
    assert api.get("/api/planning/runs?limit=0").status_code == 422
    assert api.post("/api/orders", json={
        "order_id": "OVERSIZED", "lines": [{"product_sku": "DEMO-MUG", "quantity": 11}],
    }).status_code == 201
    assert post(api, "optimize", {"order_ids": ["OVERSIZED"]}).status_code == 422


def test_startup_adds_history_storage_to_existing_database(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    db = Database(path)
    with db.connect() as connection:
        connection.executescript(SCHEMA.split("CREATE TABLE IF NOT EXISTS planning_runs", 1)[0])
        connection.execute("INSERT INTO orders (order_id) VALUES ('PREEXISTING')")
    with TestClient(create_app(Settings(path))) as api:
        assert api.get("/api/planning/runs").json() == []
        with db.connect() as connection:
            assert connection.execute("SELECT order_id FROM orders").fetchone()[0] == "PREEXISTING"
            assert connection.execute("PRAGMA foreign_key_list(planning_runs)").fetchone()["table"] == "planning_runs"
