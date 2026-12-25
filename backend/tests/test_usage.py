from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.cli import seed_demo
from backend.app.database import Database
from backend.app.main import create_app
from backend.app.planning import service, usage
from backend.app.settings import Settings

ORDERS = [f"DEMO-{index:03}" for index in range(1, 5)]


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "usage.sqlite3"
    seed_demo(Database(path))
    with TestClient(create_app(Settings(path))) as api:
        yield api, path


def run(client, ids=None, *, route="optimize", key=None, mode="cost-first"):
    return client.post(
        f"/api/planning/{route}",
        json={"order_ids": ids if ids is not None else ORDERS, "mode": mode, "stage_time_limit_ms": 5000},
        headers={"Idempotency-Key": key} if key else {},
    )


def test_benchmark_counts_global_once_and_scenario_catalogues_and_history_are_free(workspace):
    api, _ = workspace
    assert api.get("/api/usage").json()["remaining"] == 50
    response = run(api, route="benchmark")
    assert response.status_code == 201, response.text
    parent = response.json()
    assert api.get("/api/usage").json()["used"] == 4
    scenario = api.post("/api/planning/scenario", json={
        "base_run_id": parent["run_id"], "stock_overrides": [{"sku": "DEMO-REC-01", "stock": 0}],
    })
    assert scenario.status_code == 201, scenario.text
    assert api.get("/api/planning/runs").status_code == 200
    assert api.get("/api/cartons").status_code == 200
    assert api.post("/api/packing/candidates", json={"order_id": "DEMO-001"}).status_code == 200
    assert api.get("/api/usage").json()["used"] == 4


def test_only_assigned_orders_count_and_bad_requests_do_not_charge(workspace):
    api, _ = workspace
    recovered = api.get("/api/cartons/DEMO-REC-01").json()
    assert api.put("/api/cartons/DEMO-REC-01", json={**recovered, "stock": 0}).status_code == 200
    assert run(api, ["UNKNOWN"]).status_code == 404
    response = run(api)
    assert response.status_code == 201, response.text
    assert response.json()["plans"][-1]["metrics"]["assigned_orders"] == 3
    assert api.get("/api/usage").json()["used"] == 3
    zero = run(api, ["DEMO-004"])
    assert zero.status_code == 201 and zero.json()["plans"][-1]["metrics"]["assigned_orders"] == 0
    assert api.get("/api/usage").json()["used"] == 3


def test_exhaustion_replay_repeat_and_month_reset(workspace, monkeypatch):
    api, path = workspace
    monkeypatch.setattr(usage, "STARTER_ORDERS", 4)
    monkeypatch.setattr(usage, "now_utc", lambda: datetime(2026, 12, 31, 23, 59, tzinfo=UTC))
    key = str(uuid4())
    first = run(api, key=key)
    assert first.status_code == 201
    assert api.get("/api/usage").json()["remaining"] == 0
    assert api.get("/api/usage").json()["resets_at_utc"] == "2027-01-01T00:00:00Z"
    repeated = run(api, list(reversed(ORDERS)), key=key)
    assert repeated.status_code == 201 and repeated.json()["run_id"] == first.json()["run_id"]
    assert run(api, key=key, mode="eco-first").status_code == 409
    assert run(api, ORDERS[:1]).status_code == 429
    assert len(api.get("/api/planning/runs").json()) == 1

    with TestClient(create_app(Settings(path))) as reopened:
        assert reopened.get("/api/usage").json()["used"] == 4
        monkeypatch.setattr(usage, "now_utc", lambda: datetime(2027, 1, 1, tzinfo=UTC))
        assert reopened.get("/api/usage").json()["remaining"] == 4
        assert run(reopened, key=key).json()["run_id"] == first.json()["run_id"]
        assert reopened.get("/api/usage").json()["used"] == 0
        assert run(reopened).status_code == 201
        assert reopened.get("/api/usage").json()["used"] == 4


@pytest.mark.parametrize("same_key", [False, True])
def test_concurrent_saves_cannot_overcharge_or_duplicate(workspace, monkeypatch, same_key):
    api, _ = workspace
    monkeypatch.setattr(usage, "STARTER_ORDERS", 1)
    original = service.plan_snapshot
    both_admitted = Barrier(2, timeout=20)

    def paused(*args, **kwargs):
        both_admitted.wait()
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "plan_snapshot", paused)
    first_key = str(uuid4())
    second_key = first_key if same_key else str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda key: run(api, ORDERS[:1], key=key), [first_key, second_key]))
    statuses = sorted(response.status_code for response in responses)
    assert statuses == ([201, 201] if same_key else [201, 429])
    if same_key:
        assert responses[0].json()["run_id"] == responses[1].json()["run_id"]
    assert api.get("/api/usage").json()["used"] == 1
    assert len(api.get("/api/planning/runs").json()) == 1


def test_failed_save_rolls_back_plan_and_allowance(workspace, monkeypatch):
    import sqlite3

    api, _ = workspace
    original = usage.insert_run

    def fail_after_insert(connection, planned):
        original(connection, planned)
        raise sqlite3.IntegrityError("synthetic write failure")

    monkeypatch.setattr(usage, "insert_run", fail_after_insert)
    assert run(api, ORDERS[:1]).status_code == 503
    assert api.get("/api/usage").json()["used"] == 0
    assert api.get("/api/planning/runs").json() == []


def test_invalid_request_key_is_rejected(workspace):
    api, _ = workspace
    assert run(api, ORDERS[:1], key="invalid-key").status_code == 422
    assert api.get("/api/usage").json()["used"] == 0
