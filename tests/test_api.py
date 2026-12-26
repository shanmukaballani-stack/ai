from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PHARMACY_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def med(days=365, **changes):
    data = {"name": "Paracetamol 500", "batch_no": "B1", "category": "Tablet",
            "manufacturer": "Cipla", "quantity": 10, "unit_price": 2.5,
            "expiry_date": (date.today() + timedelta(days=days)).isoformat()}
    return {**data, **changes}


def add(client, **kwargs):
    response = client.post("/medicines", json=med(**kwargs))
    assert response.status_code == 201, response.text
    return response.json()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_create_and_read(client):
    created = add(client)
    assert client.get(f"/medicines/{created['id']}").json() == created


def test_update(client):
    item = add(client)
    response = client.put(f"/medicines/{item['id']}", json=med(quantity=99))
    assert response.status_code == 200
    assert response.json()["quantity"] == 99


def test_delete(client):
    item = add(client)
    assert client.delete(f"/medicines/{item['id']}").status_code == 204
    assert client.get(f"/medicines/{item['id']}").status_code == 404


@pytest.mark.parametrize("method,path,body", [
    ("get", "/medicines/999", None),
    ("put", "/medicines/999", med()),
    ("delete", "/medicines/999", None),
    ("post", "/medicines/999/dispense", {"quantity": 1}),
])
def test_missing_medicine_is_404(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 404


@pytest.mark.parametrize("changes", [
    {"name": "   "}, {"batch_no": ""}, {"category": ""}, {"quantity": -1},
    {"quantity": 1.5}, {"unit_price": 0}, {"expiry_date": "2027-02-30"},
    {"expiry_date": "1999-01-01"}, {"unexpected": "field"},
])
def test_invalid_input_is_422(client, changes):
    assert client.post("/medicines", json=med(**changes)).status_code == 422


def test_duplicate_batch_is_409_ignoring_case(client):
    add(client)
    response = client.post("/medicines", json=med(name="PARACETAMOL 500", batch_no="b1"))
    assert response.status_code == 409


def test_update_into_duplicate_is_409(client):
    add(client)
    other = add(client, batch_no="B2")
    assert client.put(f"/medicines/{other['id']}", json=med()).status_code == 409


@pytest.mark.parametrize("days,status", [
    (-1, "expired"), (0, "near_expiry"), (30, "near_expiry"), (31, "ok"),
])
def test_status_boundaries(client, days, status):
    assert add(client, days=days)["status"] == status


def test_search_and_filters(client):
    add(client)
    add(client, name="Cough Syrup", batch_no="C9", category="Syrup", days=-5)

    def names(**params):
        return [m["name"] for m in client.get("/medicines", params=params).json()]

    assert names(search="cough") == ["Cough Syrup"]
    assert names(search="c9") == ["Cough Syrup"]
    assert names(category="tablet") == ["Paracetamol 500"]
    assert names(status="expired") == ["Cough Syrup"]
    assert client.get("/medicines", params={"status": "bad"}).status_code == 422


def test_alerts_respect_window_and_skip_empty_stock(client):
    add(client, batch_no="soon", days=45)
    add(client, batch_no="empty", days=-1, quantity=0)
    assert client.get("/alerts").json() == []
    assert [m["batch_no"] for m in client.get("/alerts?days=60").json()] == ["soon"]
    assert client.get("/alerts?days=0").status_code == 422


def test_summary(client):
    add(client, batch_no="A", days=-1)
    add(client, batch_no="B", days=10, quantity=4)
    add(client, batch_no="C")
    assert client.get("/summary").json() == {
        "total_batches": 3, "total_units": 24, "expired": 1, "near_expiry": 1,
        "ok": 1, "expired_value": 25.0, "near_expiry_value": 10.0}


def test_dispense_reduces_stock_and_is_recorded(client):
    item = add(client)
    response = client.post(f"/medicines/{item['id']}/dispense", json={"quantity": 3})
    assert response.status_code == 201
    assert client.get(f"/medicines/{item['id']}").json()["quantity"] == 7
    assert client.get("/dispensings").json()[0]["quantity"] == 3


@pytest.mark.parametrize("days,quantity,message", [
    (-1, 1, "expired"), (100, 11, "Not enough stock"),
])
def test_dispense_refused(client, days, quantity, message):
    item = add(client, days=days)
    response = client.post(f"/medicines/{item['id']}/dispense", json={"quantity": quantity})
    assert response.status_code == 409
    assert message in response.json()["detail"]
    assert client.get(f"/medicines/{item['id']}").json()["quantity"] == 10
    assert client.get("/dispensings").json() == []


@pytest.mark.parametrize("quantity", [0, -2, 1.5])
def test_dispense_invalid_quantity(client, quantity):
    item = add(client)
    response = client.post(f"/medicines/{item['id']}/dispense", json={"quantity": quantity})
    assert response.status_code == 422


def test_cannot_delete_batch_with_history(client):
    item = add(client)
    client.post(f"/medicines/{item['id']}/dispense", json={"quantity": 1})
    assert client.delete(f"/medicines/{item['id']}").status_code == 409
