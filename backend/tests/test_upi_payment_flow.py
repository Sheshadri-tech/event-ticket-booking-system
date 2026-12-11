from urllib.parse import parse_qs, urlparse


def test_initiate_upi_payment_returns_dynamic_intent(client):
    response = client.post(
        "/api/payments/upi/initiate",
        json={"hold_id": "hold-123", "amount": 1499.50},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["payment_intent_id"]
    assert data["expires_at"]
    assert data["status"] == "PENDING"

    parsed = urlparse(data["upi_intent_url"])
    assert parsed.scheme == "upi"
    assert parsed.netloc == "pay"
    assert parse_qs(parsed.query) == {
        "pa": ["eventpass@upi"],
        "pn": ["EventPass"],
        "tr": [data["payment_intent_id"]],
        "am": ["1499.50"],
        "cu": ["INR"],
    }

    second = client.post(
        "/api/payments/upi/initiate",
        json={"hold_id": "hold-456", "amount": 1499.50},
    )
    assert second.status_code == 201
    assert second.json()["payment_intent_id"] != data["payment_intent_id"]


def test_upi_payment_status_can_be_simulated_as_success_or_failure(client):
    created = client.post(
        "/api/payments/upi/initiate",
        json={"hold_id": "hold-status", "amount": 250},
    ).json()
    payment_id = created["payment_intent_id"]

    pending = client.get(f"/api/payments/{payment_id}/status")
    assert pending.status_code == 200
    assert pending.json()["status"] == "PENDING"

    approved = client.post(
        f"/api/payments/{payment_id}/simulate-upi", json={"status": "SUCCESS"}
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "SUCCESS"
    assert client.get(f"/api/payments/{payment_id}/status").json()["status"] == "SUCCESS"

    failed_payment = client.post(
        "/api/payments/upi/initiate",
        json={"hold_id": "hold-failed", "amount": 250},
    ).json()["payment_intent_id"]
    failed = client.post(
        f"/api/payments/{failed_payment}/simulate-upi", json={"status": "FAILED"}
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "FAILED"


def test_unknown_upi_payment_returns_not_found(client):
    assert client.get("/api/payments/missing/status").status_code == 404
    assert client.post("/api/payments/missing/simulate-upi", json={"status": "SUCCESS"}).status_code == 404
