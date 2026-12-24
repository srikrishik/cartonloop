import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app.cli import seed_demo
from backend.app.database import Database
from backend.app.errors import DataError
from backend.app.main import create_app
from backend.app.settings import Settings

PRODUCT = {
    "sku": "P1", "name": "Test notebook", "length_mm": 100, "width_mm": 80,
    "height_mm": 20, "mass_g": 90, "rotations": ["LWH", "WLH"], "clearance_mm": 0,
}
CARTON = {
    "sku": "C1", "name": "Test carton", "internal_length_mm": 150,
    "internal_width_mm": 120, "internal_height_mm": 100, "external_length_mm": 155,
    "external_width_mm": 125, "external_height_mm": 105, "tare_g": 30,
    "max_payload_g": 500, "material": "Paperboard", "unit_cost_minor": 800,
    "stock": 2, "kind": "new", "condition": "Good",
}
PRODUCT_CSV = (
    "sku,name,length_mm,width_mm,height_mm,mass_g,rotations,clearance_mm,fragile\n"
)
CSV_HEADERS = {"Content-Type": "text/csv; charset=utf-8"}


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.sqlite3"


@pytest.fixture
def client(db_path):
    with TestClient(create_app(Settings(db_path))) as api:
        yield api


def upload(client, resource, data):
    return client.post(f"/api/imports/{resource}", content=data, headers=CSV_HEADERS)


def test_health_and_overview(client, db_path):
    assert client.get("/api/health").json() == {"status": "ok", "database": "connected"}
    assert client.get("/api/overview").json() == {"products": 0, "cartons": 0, "orders": 0}
    assert client.get("/openapi.json").status_code == 200
    with Database(db_path).connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    db_path.rename(db_path.with_suffix(".backup"))
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["detail"][0]["field"] == "database"


def test_product_create_retrieve_update_and_delete(client):
    created = client.post("/api/products", json=PRODUCT)
    assert created.status_code == 201
    assert created.json()["fragile"] is True
    assert created.json()["stackable"] is False
    assert created.json()["max_top_load_g"] is None
    assert client.get("/api/products").json() == [created.json()]
    assert client.get("/api/products/P1").json() == created.json()
    assert client.post("/api/products", json=PRODUCT).status_code == 409
    response = client.put("/api/products/P1", json={**PRODUCT, "name": "Changed"})
    assert response.status_code == 200
    assert client.get("/api/products/P1").json()["name"] == "Changed"
    assert client.put("/api/products/P1", json={**PRODUCT, "sku": "P2"}).status_code == 422
    assert client.delete("/api/products/P1").status_code == 204
    assert client.get("/api/products/P1").status_code == 404
    assert client.delete("/api/products/P1").status_code == 404


@pytest.mark.parametrize(("field", "value"), [
    ("length_mm", 0), ("mass_g", "80"), ("length_mm", True), ("name", "  "),
    ("rotations", []), ("rotations", ["XYZ"]), ("rotations", ["LWH", "LWH"]),
    ("clearance_mm", -1), ("max_top_load_g", 100), ("fragile", "false"),
])
def test_product_validation(client, field, value):
    response = client.post("/api/products", json={**PRODUCT, field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"].startswith(field)
    assert client.get("/api/products").json() == []


def test_carton_management_and_individual_identity(client):
    created = client.post("/api/cartons", json=CARTON)
    assert created.status_code == 201
    assert created.json()["material_mass_g"] is None
    assert client.get("/api/cartons/C1").json() == created.json()
    recovered = {**CARTON, "sku": "ASSET-1", "kind": "recovered", "stock": 1,
                 "individual_asset": True, "inspection": "passed", "approval": "approved"}
    assert client.post("/api/cartons", json=recovered).status_code == 201
    assert client.post("/api/cartons", json=recovered).status_code == 409
    assert client.put("/api/cartons/ASSET-1", json={**recovered, "stock": 0}).json()["stock"] == 0
    assert len(client.get("/api/cartons").json()) == 2
    assert client.delete("/api/cartons/C1").status_code == 204


@pytest.mark.parametrize(("field", "value"), [
    ("internal_length_mm", 200), ("external_height_mm", 0), ("stock", -1),
    ("material_mass_g", 31), ("unit_cost_minor", -1), ("max_payload_g", 0),
    ("approval", "approved"), ("preparation_cost_minor", 1), ("individual_asset", True),
])
def test_carton_validation(client, field, value):
    response = client.post("/api/cartons", json={**CARTON, field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"] == field
    assert client.get("/api/cartons").json() == []


def test_multi_product_order_and_safe_product_deletion(client):
    for sku in ("P1", "P2"):
        assert client.post("/api/products", json={**PRODUCT, "sku": sku}).status_code == 201
    order = {"order_id": "O1", "lines": [{"product_sku": "P2", "quantity": 2}, {"product_sku": "P1", "quantity": 1}]}
    assert client.post("/api/orders", json=order).status_code == 201
    assert client.get("/api/orders/O1").json() == order
    assert client.get("/api/orders").json() == [order]
    assert client.delete("/api/products/P2").status_code == 409
    assert client.put("/api/orders/O1", json={**order, "lines": order["lines"][1:]}).status_code == 200
    assert client.delete("/api/products/P2").status_code == 204
    assert client.delete("/api/orders/O1").status_code == 204
    assert client.delete("/api/products/P1").status_code == 204
    assert client.get("/api/orders").json() == []


@pytest.mark.parametrize("lines", [
    [], [{"product_sku": "P1", "quantity": 0}], [{"product_sku": "P1", "quantity": 1.5}],
    [{"product_sku": "P1", "quantity": 1}, {"product_sku": "P1", "quantity": 2}],
    [{"product_sku": "P1", "quantity": 1}, {"product_sku": "MISSING", "quantity": 1}],
])
def test_invalid_order_create_and_update_are_atomic(client, lines):
    assert client.post("/api/products", json=PRODUCT).status_code == 201
    assert client.post("/api/orders", json={"order_id": "O1", "lines": lines}).status_code == 422
    assert client.get("/api/orders").json() == []
    valid = {"order_id": "O1", "lines": [{"product_sku": "P1", "quantity": 3}]}
    assert client.post("/api/orders", json=valid).status_code == 201
    assert client.put("/api/orders/O1", json={**valid, "lines": lines}).status_code == 422
    assert client.get("/api/orders/O1").json() == valid


def test_persistence_across_app_restarts(db_path):
    settings = Settings(db_path)
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/products", json=PRODUCT).status_code == 201
        assert client.post("/api/cartons", json=CARTON).status_code == 201
        order = {"order_id": "O1", "lines": [{"product_sku": "P1", "quantity": 4}]}
        assert client.post("/api/orders", json=order).status_code == 201
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/overview").json() == {"products": 1, "cartons": 1, "orders": 1}
        assert client.get("/api/orders/O1").json() == order
    with Database(db_path).connect() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO order_lines VALUES ('O1', 'ABSENT', 1, 1)")


def test_csv_import_success_for_all_resources(client):
    products = "\ufeff" + PRODUCT_CSV + 'P1,"Notebook, small",100,80,20,90,LWH|WLH,0,FALSE\nP2,Pen,20,10,10,5,LWH,0,true\n'
    assert upload(client, "products", products).json() == {"records_created": 2, "rows_imported": 2}
    assert client.get("/api/products/P1").json()["name"] == "Notebook, small"
    assert client.get("/api/products/P1").json()["fragile"] is False
    header = ",".join(CARTON)
    values = ",".join(str(value) for value in CARTON.values())
    assert upload(client, "cartons", f"{header}\n{values}\n").status_code == 201
    assert client.get("/api/cartons/C1").json()["material_mass_g"] is None
    response = upload(client, "orders", "order_id,product_sku,quantity\nO1,P1,1\nO2,P2,3\nO1,P2,2\n")
    assert response.json() == {"records_created": 2, "rows_imported": 3}
    assert len(client.get("/api/orders/O1").json()["lines"]) == 2


@pytest.mark.parametrize(("content", "row", "field"), [
    ("sku,name\nP1,Notebook\n", 1, "clearance_mm"),
    (PRODUCT_CSV + "P1,Good,1,1,1,1,LWH,0,false\nP2,Bad,1.5,1,1,1,LWH,0,false\n", 3, "length_mm"),
    (PRODUCT_CSV + "P1,Bad,1,1,1,1,LWH,0,yes\n", 2, "fragile"),
    (PRODUCT_CSV + "P1,A,1,1,1,1,LWH,0,false\nP1,B,1,1,1,1,LWH,0,false\n", 3, "sku"),
    (PRODUCT_CSV + 'P1,"unterminated\n', 2, "file"),
    (PRODUCT_CSV + "P1,wrong,number,of,columns\n", 2, "file"),
])
def test_csv_failures_report_row_and_field_and_change_nothing(client, content, row, field):
    response = upload(client, "products", content)
    assert response.status_code == 422
    assert any(issue.get("row") == row and issue["field"] == field for issue in response.json()["detail"])
    assert client.get("/api/products").json() == []


def test_csv_conflicts_and_bad_references_never_partially_write(client):
    assert client.post("/api/products", json=PRODUCT).status_code == 201
    response = upload(client, "products", PRODUCT_CSV + "P2,New,1,1,1,1,LWH,0,false\nP1,Changed,1,1,1,1,LWH,0,false\n")
    assert response.status_code == 422
    assert response.json()["detail"][0]["row"] == 3
    assert client.get("/api/products/P1").json()["name"] == PRODUCT["name"]
    assert client.get("/api/products/P2").status_code == 404
    response = upload(client, "orders", "order_id,product_sku,quantity\nO1,P1,1\nO2,P1,2\nO2,MISSING,1\n")
    assert response.status_code == 422
    assert response.json()["detail"][0]["row"] == 4
    assert client.get("/api/orders").json() == []


def test_csv_content_type_encoding_and_size(client):
    assert client.post("/api/imports/products", json={}).status_code == 415
    assert upload(client, "products", b"\xff").status_code == 422
    assert upload(client, "products", b"x" * (1024 * 1024 + 1)).status_code == 413


def test_seed_is_deterministic_and_preserves_unrelated_data(client, db_path, tmp_path):
    assert client.post("/api/products", json=PRODUCT).status_code == 201
    expected = {"products": 4, "cartons": 6, "orders": 4}
    assert seed_demo(Database(db_path)) == expected
    assert seed_demo(Database(db_path)) == dict.fromkeys(expected, 0)
    other = tmp_path / "other.sqlite3"
    assert seed_demo(Database(other)) == expected
    with TestClient(create_app(Settings(other))) as second:
        for resource in expected:
            assert second.get(f"/api/{resource}").json() == [
                row for row in client.get(f"/api/{resource}").json() if row.get("sku") != "P1"
            ]
    assert client.get("/api/products/P1").json()["name"] == PRODUCT["name"]


def test_seed_conflict_rolls_back_all_catalogues(client, db_path):
    conflict = {**CARTON, "sku": "DEMO-SMALL"}
    assert client.post("/api/cartons", json=conflict).status_code == 201
    with pytest.raises(DataError, match="DEMO-SMALL already exists"):
        seed_demo(Database(db_path))
    assert client.get("/api/overview").json() == {"products": 0, "cartons": 1, "orders": 0}
    assert client.get("/api/cartons/DEMO-SMALL").json()["name"] == CARTON["name"]
