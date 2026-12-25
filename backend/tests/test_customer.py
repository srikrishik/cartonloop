from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.cli import seed_demo
from backend.app.database import Database
from backend.app.main import create_app
from backend.app.settings import Settings

ORDERS = [f"DEMO-{index:03}" for index in range(1, 5)]


@pytest.fixture
def customer_api(tmp_path):
    path = tmp_path / "customer.sqlite3"
    seed_demo(Database(path))
    with TestClient(create_app(Settings(path))) as client:
        yield client, path


def assess(client, **changes):
    return client.post("/api/customer/assessment", json={
        "monthly_orders": 30, "typical_items_per_order": 1,
        **changes,
    })


def test_simple_assessment_and_essential_protection(customer_api):
    api, _ = customer_api
    response = assess(api, product_skus=["DEMO-NOTEBOOK"], software_budget_minor=100_000)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["products"][0]["dimensions_mm"] == [210, 148, 18]
    assert result["products"][0]["mass_g"] == 280
    assert result["products"][0]["eligible_carton_types"] > 0
    assert result["recovered_cartons"] == 1
    rules = {entry["feature"]["id"]: entry for entry in result["recommendations"]}
    assert rules["protection"]["level"] == "essential"
    assert rules["protection"]["feature"]["monthly_fee_minor"] == 0
    assert rules["batch-insights"]["level"] == "not-needed"
    assert rules["scanning"]["level"] == "planned"
    assert all(entry["reason"] for entry in rules.values())
    assert result["suggested_quote"]["modules"] == []


def test_manual_measurements_and_missing_protection(customer_api):
    api, _ = customer_api
    response = assess(
        api, manual_product={"name": "Sample", "length_mm": 100, "fragile": True, "clearance_mm": 0},
        priorities=["cost"], use_catalogue_stock=False, new_cartons=15,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mode"] == "cost-first"
    assert result["new_cartons"] == 15 and result["recovered_cartons"] is None
    product = result["products"][0]
    assert product["eligible_carton_types"] is None
    assert any("clearance" in note for note in product["confirmations"])
    assert any("millimetres" in note for note in product["confirmations"])
    assert any("Weigh" in note for note in product["confirmations"])
    assert any("stock counts" in note for note in result["confirmations"])


def test_assessment_uses_geometry_and_payload_for_sizing_screen(customer_api):
    api, _ = customer_api
    base = {"name": "Measured sample", "length_mm": 100, "width_mm": 70, "height_mm": 65, "clearance_mm": 0}
    measured = assess(api, manual_product={**base, "mass_g": 120}).json()["products"][0]
    heavy = assess(api, manual_product={**base, "mass_g": 99_999}).json()["products"][0]
    assert measured["eligible_carton_types"] > 0
    assert heavy["eligible_carton_types"] == 0


def test_optional_modules_personalized_to_need_and_budget(customer_api):
    api, _ = customer_api
    response = assess(
        api, product_skus=["DEMO-MUG"], monthly_orders=100, typical_items_per_order=3,
        software_budget_minor=14_900, priorities=["materials"],
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mode"] == "eco-first"
    assert [entry["id"] for entry in result["suggested_quote"]["modules"]] == ["more-orders"]
    rules = {entry["feature"]["id"]: entry for entry in result["recommendations"]}
    assert rules["circular-planning"]["level"] == "optional"
    assert "leaves this module out" in rules["circular-planning"]["reason"]


@pytest.mark.parametrize("changes", [
    {},
    {"product_skus": ["DEMO-MUG", "DEMO-MUG"]},
    {"product_skus": ["DEMO-MUG"], "manual_product": {"name": "Sample"}},
    {"manual_product": {"name": "Sample", "mass_g": -1}},
    {"manual_product": {"name": "Sample", "length_mm": 1.5}},
    {"product_skus": ["DEMO-MUG"], "monthly_orders": 0},
    {"product_skus": ["DEMO-MUG"], "new_cartons": 1},
])
def test_invalid_assessments_rejected(customer_api, changes):
    api, _ = customer_api
    assert assess(api, **changes).status_code == 422


def test_assessment_can_read_a_csv_import(customer_api):
    api, _ = customer_api
    csv = ("sku,name,length_mm,width_mm,height_mm,mass_g,rotations,clearance_mm\n"
           "CSV-SAMPLE,Synthetic sample,20,30,40,10,LWH,0\n")
    assert api.post("/api/imports/products", content=csv, headers={"Content-Type": "text/csv"}).status_code == 201
    result = assess(api, product_skus=["CSV-SAMPLE"])
    assert result.status_code == 200
    assert result.json()["products"][0]["sku"] == "CSV-SAMPLE"


def test_quote_is_illustrative_and_option_totals_are_authoritative(customer_api):
    api, _ = customer_api
    response = api.post("/api/customer/quote", json={"modules": ["circular-planning", "more-orders"]})
    assert response.status_code == 200
    assert response.json()["monthly_service_fee_minor"] == 22_800
    assert response.json()["proposed_monthly_orders"] == 250
    assert api.get("/api/usage").json()["limit"] == 50
    assert api.post("/api/customer/quote", json={"modules": ["packing"]}).status_code == 422
    assert api.post("/api/customer/quote", json={"modules": ["batch-insights", "batch-insights"]}).status_code == 422


def savings(client, before, after, **changes):
    return client.post("/api/customer/savings", json={
        "costs": {"source": "manual", "baseline_per_order_minor": before, "optimized_per_order_minor": after},
        "monthly_shipments": 100, **changes,
    })


def test_savings_net_annual_and_ceil_break_even(customer_api):
    api, _ = customer_api
    result = savings(api, 4000, 2800, modules=["batch-insights"], monthly_operating_expenses_minor=2500).json()
    assert result["gross_monthly_minor"] == 120_000
    assert result["net_monthly_minor"] == 107_600
    assert result["annualized_net_minor"] == 1_291_200
    assert result["break_even_shipments"] == 11
    assert result["packaging_reduction_percent"] == 30.0


@pytest.mark.parametrize(("before", "after", "gross", "percent"), [
    (0, 500, -50_000, None), (400, 400, 0, 0), (400, 600, -20_000, -50),
])
def test_savings_zero_negative_and_unavailable_break_even(customer_api, before, after, gross, percent):
    api, _ = customer_api
    result = savings(api, before, after).json()
    assert result["gross_monthly_minor"] == result["net_monthly_minor"] == gross
    assert result["break_even_shipments"] is None
    assert result["packaging_reduction_percent"] == percent


def test_saved_benchmark_savings_use_only_matched_orders(customer_api):
    api, _ = customer_api
    run = api.post("/api/planning/benchmark", json={
        "order_ids": ORDERS, "mode": "cost-first", "stage_time_limit_ms": 5000,
    }).json()
    result = api.post("/api/customer/savings", json={
        "costs": {"source": "benchmark", "run_id": run["run_id"], "baseline": "independent"},
        "monthly_shipments": 120,
    }).json()
    assert result["matched_orders"] == ORDERS[:3]
    assert result["baseline_per_order_minor"] == 1083
    assert result["optimized_per_order_minor"] == 1533
    assert result["gross_monthly_minor"] == -54_000
    assert result["break_even_shipments"] is None


def test_non_benchmark_and_missing_costs_require_input(customer_api):
    api, _ = customer_api
    run = api.post("/api/planning/optimize", json={"order_ids": ORDERS[:1], "stage_time_limit_ms": 5000}).json()
    actual = api.post("/api/customer/savings", json={
        "costs": {"source": "benchmark", "run_id": run["run_id"], "baseline": "conventional"},
        "monthly_shipments": 20,
    })
    assert actual.status_code == 422
    assert api.post("/api/customer/savings", json={"costs": {"source": "manual"}, "monthly_shipments": 20}).status_code == 422


@pytest.mark.parametrize(("question", "snippet"), [
    ("Can I upload a CSV?", "headers"),
    ("What is the eco-first mode?", "material mass"),
    ("Does CartonLoop certify fragile items?", "operator review"),
    ("How do I simulate a stock shortage?", "snapshot"),
    ("What counts toward the free allowance?", "50 assigned orders"),
    ("Why is my optimization unavailable?", "order and products exist"),
    ("How do I contact support?", "local ticket"),
])
def test_local_assistant_answers_curated_questions(customer_api, question, snippet):
    api, _ = customer_api
    answer = api.post("/api/support/answer", json={"question": question}).json()
    assert answer["matched"] and snippet in answer["answer"]
    assert answer["actions"]


def test_unknown_question_offers_escalation(customer_api):
    api, _ = customer_api
    answer = api.post("/api/support/answer", json={"question": "What was the first album by this musical group?"}).json()
    assert not answer["matched"] and "confident" in answer["answer"]
    assert answer["actions"][0]["href"] == "#support/ticket"


def test_ticket_persists_without_echoing_personal_info(customer_api, caplog):
    api, path = customer_api
    fake_contact = "operator@example.invalid"
    body = {"category": "packing", "description": "Synthetic request about the packing viewer.", "contact": fake_contact}
    response = api.post("/api/support/tickets", json=body)
    assert response.status_code == 201, response.text
    ticket = response.json()
    assert ticket["status"] == "saved"
    assert fake_contact not in response.text and body["description"] not in response.text and fake_contact not in caplog.text
    with TestClient(create_app(Settings(path))) as reopened:
        assert reopened.get(f"/api/support/tickets/{ticket['reference']}").json() == ticket
    assert api.get(f"/api/support/tickets/{uuid4()}").status_code == 404


@pytest.mark.parametrize("body", [
    {"category": "invalid", "description": "Synthetic support issue."},
    {"category": "packing", "description": "short"},
    {"category": "other", "description": "This is an example ticket.", "contact": "unsupported"},
    {"category": "other", "description": "x" * 2001},
])
def test_invalid_tickets_rejected(customer_api, body):
    api, path = customer_api
    assert api.post("/api/support/tickets", json=body).status_code == 422
    with Database(path).connect() as connection:
        assert connection.execute("SELECT count(*) FROM support_tickets").fetchone()[0] == 0


def test_contact_links_require_configuration(customer_api, tmp_path):
    api, _ = customer_api
    assert api.get("/api/support/info").json()["email"] is None
    assert api.get("/api/support/info").json()["phone"] is None
    with TestClient(create_app(Settings(tmp_path / "contacts.sqlite3", "operator@example.invalid", "+1 202 555 0100"))) as configured:
        info = configured.get("/api/support/info").json()
        assert info["email"] == "operator@example.invalid"
        assert info["phone"] == "+1 202 555 0100"
