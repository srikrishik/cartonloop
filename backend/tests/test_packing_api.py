from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from backend.app.cli import seed_demo
from backend.app.database import Database
from backend.app.main import create_app
from backend.app.settings import Settings


@contextmanager
def demo_api(tmp_path):
    path = tmp_path / "packing-api.sqlite3"
    seed_demo(Database(path))
    with TestClient(create_app(Settings(path))) as api:
        yield api, path


def test_synthetic_demo_candidates_through_api_and_database_is_unchanged(tmp_path):
    with demo_api(tmp_path) as (api, path):
        before = path.read_bytes()
        orders = api.get("/api/orders").json()
        stock = api.get("/api/cartons").json()
        assert len(orders) == 4
        for order in orders:
            response = api.post("/api/packing/candidates", json={"order_id": order["order_id"]})
            assert response.status_code == 200, response.text
            payload = response.json()
            assert payload["order_id"] == order["order_id"]
            assert payload["status"] == "candidates_found" and payload["advisory"] is True
            assert payload["statistics"]["rejected_layouts"] == 0
            assert payload["statistics"]["returned_candidates"] == len(payload["candidates"]) > 0
            expected = {line["product_sku"]: line["quantity"] for line in order["lines"]}
            for candidate in payload["candidates"]:
                assert candidate["validation"]["valid"] is True
                placed = [
                    placement for box in candidate["layout"]["cartons"] for placement in box["placements"]
                ]
                ids = [placement["item_id"] for placement in placed]
                assert len(set(ids)) == len(ids) == sum(expected.values())
                assert {sku: sum(p["product_sku"] == sku for p in placed) for sku in expected} == expected
            if order["order_id"] == "DEMO-004":
                assert all(option["carton_usage"] == [{"sku": "DEMO-REC-01", "quantity": 1}] for option in payload["candidates"])
        assert api.get("/api/cartons").json() == stock
        assert path.read_bytes() == before


@pytest.mark.parametrize("request_body", [
    {"order_id": "DEMO-001", "max_candidates": 0},
    {"order_id": "DEMO-001", "max_candidates": True},
    {"order_id": "DEMO-001", "max_candidates": 41},
    {"order_id": "DEMO-001", "max_cartons_per_candidate": 11},
    {"order_id": "DEMO-001", "unexpected": 99},
    {"order_id": "bad id"},
    {},
])
def test_invalid_packing_requests_use_existing_error_convention(tmp_path, request_body):
    with demo_api(tmp_path) as (api, _):
        response = api.post("/api/packing/candidates", json=request_body)
        assert response.status_code == 422
        assert response.json()["detail"][0]["field"]


def test_missing_and_oversized_order_are_distinct_from_no_candidate(tmp_path):
    with demo_api(tmp_path) as (api, _):
        missing = api.post("/api/packing/candidates", json={"order_id": "ABSENT"})
        assert missing.status_code == 404 and missing.json()["detail"][0]["field"] == "order_id"
        order = {"order_id": "LARGE", "lines": [{"product_sku": "DEMO-TEA", "quantity": 11}]}
        assert api.post("/api/orders", json=order).status_code == 201
        excess = api.post("/api/packing/candidates", json={"order_id": "LARGE"})
        assert excess.status_code == 422 and "10 physical items" in excess.json()["detail"][0]["message"]
        recovered = api.get("/api/cartons/DEMO-REC-01").json()
        assert api.put("/api/cartons/DEMO-REC-01", json={**recovered, "stock": 0}).status_code == 200
        empty = api.post("/api/packing/candidates", json={"order_id": "DEMO-004"})
        assert empty.status_code == 200
        assert empty.json()["status"] == "no_candidate_found"
        assert not empty.json()["candidates"]


def test_api_reports_applied_output_limit_and_openapi_schema(tmp_path):
    with demo_api(tmp_path) as (api, _):
        response = api.post("/api/packing/candidates", json={"order_id": "DEMO-003", "max_candidates": 1}).json()
        assert len(response["candidates"]) == 1
        assert response["statistics"]["omitted_candidates"] >= 1
        assert "candidate_limit" in response["truncation_reasons"]
        operation = api.get("/openapi.json").json()["paths"]["/api/packing/candidates"]["post"]
        assert "200" in operation["responses"]
