"""Functional tests of the Streamlit pages against the real API."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from backend.main import app

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
sys.path.insert(0, str(FRONTEND))
import api_client  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PHARMACY_DB", str(tmp_path / "ui.db"))
    with TestClient(app) as test_client:
        monkeypatch.setattr(api_client.requests, "request",
                            lambda method, url, timeout, **kw: _adapt(
                                test_client.request(method, url.replace(api_client.API_URL, ""), **kw)))
        yield test_client


def _adapt(response):
    response.ok = response.is_success
    return response


def add(client, name, days, quantity=10):
    body = {"name": name, "batch_no": name[:3], "category": "Tablet", "quantity": quantity,
            "unit_price": 2.0, "expiry_date": (date.today() + timedelta(days=days)).isoformat()}
    return client.post("/medicines", json=body).json()


def open_page(name):
    ui = AppTest.from_file(str(FRONTEND / "app.py"), default_timeout=30).run()
    return ui.sidebar.radio[0].set_value(name).run()


def test_add_form_is_cleared_after_saving(client):
    ui = open_page("Add medicine")
    ui.text_input[0].input("Aspirin")
    ui.text_input[1].input("A-1")
    ui.button[0].click().run()
    assert not ui.exception
    assert [m["name"] for m in client.get("/medicines").json()] == ["Aspirin"]
    assert ui.text_input[0].value == ""


def test_add_form_keeps_input_after_an_error(client):
    ui = open_page("Add medicine")
    ui.text_input[0].input("Aspirin")
    ui.button[0].click().run()  # batch number missing
    assert ui.error
    assert ui.text_input[0].value == "Aspirin"


def test_dashboard_shows_safe_stock(client):
    add(client, "Long-expiry tablet", 10000, quantity=1)
    ui = open_page("Dashboard")

    assert not ui.exception
    assert any(item.value == "Safe stock" for item in ui.subheader)
    assert len(ui.dataframe) == 1


def test_dispense_keeps_the_selected_batch(client):
    add(client, "Expired one", -5)
    good = add(client, "Good one", 100)
    ui = open_page("Dispense / sell")
    ui.selectbox[0].set_value(good["id"]).run()
    ui.button[0].click().run()
    assert not ui.exception
    assert ui.selectbox[0].value == good["id"]
    assert client.get(f"/medicines/{good['id']}").json()["quantity"] == 9
    assert ui.selectbox[0].options[1].endswith("qty 9")


def test_edit_saves_and_keeps_the_selected_batch(client):
    add(client, "First", 10)
    second = add(client, "Second", 100)
    ui = open_page("Edit or delete")
    ui.selectbox[0].set_value(second["id"]).run()
    ui.text_input[0].input("Renamed")
    next(b for b in ui.button if b.label == "Save").click().run()
    assert not ui.exception
    assert ui.selectbox[0].value == second["id"]
    assert client.get(f"/medicines/{second['id']}").json()["name"] == "Renamed"


def test_delete_needs_confirmation(client):
    add(client, "Aspirin", 100)
    ui = open_page("Edit or delete")
    delete = next(b for b in ui.button if b.label == "Delete batch")
    assert delete.disabled
    ui.checkbox[0].check().run()
    next(b for b in ui.button if b.label == "Delete batch").click().run()
    assert client.get("/medicines").json() == []
