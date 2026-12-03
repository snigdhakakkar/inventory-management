"""
Tests for purchase order API endpoints.
"""
import pytest

import mock_data


@pytest.fixture(autouse=True)
def clear_purchase_orders():
    """Keep tests isolated: purchase orders live in shared in-memory state."""
    mock_data.purchase_orders.clear()
    yield
    mock_data.purchase_orders.clear()


def valid_payload(backlog_item_id="1", **overrides):
    payload = {
        "backlog_item_id": backlog_item_id,
        "supplier_name": "Acme Supply Co",
        "quantity": 350,
        "unit_cost": 12.5,
        "expected_delivery_date": "2025-11-15",
        "notes": "Rush order",
    }
    payload.update(overrides)
    return payload


def get_backlog_item(client, backlog_item_id):
    return next(b for b in client.get("/api/backlog").json() if b["id"] == backlog_item_id)


class TestPurchaseOrderEndpoints:
    """Test suite for purchase order endpoints."""

    def test_create_purchase_order(self, client):
        """Test creating a purchase order returns the expected structure."""
        response = client.post("/api/purchase-orders", json=valid_payload())
        assert response.status_code == 201

        po = response.json()
        assert isinstance(po["id"], str)
        assert po["backlog_item_id"] == "1"
        assert po["supplier_name"] == "Acme Supply Co"
        assert po["quantity"] == 350
        assert po["unit_cost"] == 12.5
        assert po["expected_delivery_date"] == "2025-11-15"
        assert po["status"] == "Pending"
        assert po["notes"] == "Rush order"
        assert "-" in po["created_date"]

    def test_create_purchase_order_without_notes(self, client):
        """Test that notes are optional."""
        payload = valid_payload()
        del payload["notes"]
        response = client.post("/api/purchase-orders", json=payload)
        assert response.status_code == 201
        assert response.json()["notes"] is None

    def test_create_purchase_order_trims_text(self, client):
        """Test that surrounding whitespace is removed from text fields."""
        response = client.post(
            "/api/purchase-orders",
            json=valid_payload(supplier_name="  Acme Supply Co  ", notes="   "),
        )
        assert response.status_code == 201
        assert response.json()["supplier_name"] == "Acme Supply Co"
        assert response.json()["notes"] is None

    def test_purchase_order_ids_are_unique(self, client):
        """Test that each purchase order gets its own id."""
        first = client.post("/api/purchase-orders", json=valid_payload("1")).json()
        second = client.post("/api/purchase-orders", json=valid_payload("2")).json()
        assert first["id"] != second["id"]

    def test_get_purchase_order_by_backlog_item(self, client):
        """Test fetching the purchase order for a backlog item."""
        created = client.post("/api/purchase-orders", json=valid_payload()).json()

        response = client.get("/api/purchase-orders/1")
        assert response.status_code == 200
        assert response.json() == created

    def test_get_purchase_order_when_none_exists(self, client):
        """Test fetching a purchase order for a backlog item that has none."""
        response = client.get("/api/purchase-orders/1")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_purchase_order_unknown_backlog_item(self, client):
        """Test that an unknown backlog item is rejected."""
        response = client.post("/api/purchase-orders", json=valid_payload("nonexistent-999"))
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_purchase_order_duplicate(self, client):
        """Test that a backlog item can only have one purchase order."""
        assert client.post("/api/purchase-orders", json=valid_payload()).status_code == 201

        response = client.post("/api/purchase-orders", json=valid_payload())
        assert response.status_code == 409
        assert "already has" in response.json()["detail"].lower()
        assert len(mock_data.purchase_orders) == 1

    @pytest.mark.parametrize("field,value", [
        ("supplier_name", "   "),
        ("quantity", 0),
        ("quantity", -5),
        ("unit_cost", 0),
        ("unit_cost", -1.5),
        ("expected_delivery_date", "11/15/2025"),
        ("expected_delivery_date", "2025-13-45"),
    ])
    def test_create_purchase_order_invalid_values(self, client, field, value):
        """Test that invalid field values are rejected and nothing is stored."""
        response = client.post("/api/purchase-orders", json=valid_payload(**{field: value}))
        assert response.status_code == 400
        assert "detail" in response.json()
        assert mock_data.purchase_orders == []

    @pytest.mark.parametrize("field", [
        "backlog_item_id", "supplier_name", "quantity", "unit_cost", "expected_delivery_date",
    ])
    def test_create_purchase_order_missing_field(self, client, field):
        """Test that each required field fails validation when omitted."""
        payload = valid_payload()
        del payload[field]
        response = client.post("/api/purchase-orders", json=payload)
        assert response.status_code == 422

    def test_backlog_item_reflects_purchase_order(self, client):
        """Test that /api/backlog exposes the purchase order id after creation."""
        before = get_backlog_item(client, "1")
        assert before["has_purchase_order"] is False
        assert before["purchase_order_id"] is None

        po = client.post("/api/purchase-orders", json=valid_payload("1")).json()

        after = get_backlog_item(client, "1")
        assert after["has_purchase_order"] is True
        assert after["purchase_order_id"] == po["id"]

        untouched = get_backlog_item(client, "2")
        assert untouched["has_purchase_order"] is False
        assert untouched["purchase_order_id"] is None
