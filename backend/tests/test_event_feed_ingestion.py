import hashlib
import hmac
import json
from datetime import datetime, timezone

from app.core.config import settings


def sign(payload):
    body = json.dumps(payload, separators=(",", ":")).encode()
    return hmac.new(settings.JWT_SECRET.encode(), body, hashlib.sha256).hexdigest(), body


def login(client, email, role="USER"):
    client.post("/api/auth/register", json={"name": role.title(), "email": email, "password": "Password123", "role": role})
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def catalog_payload(price=1200, venue="Palace Grounds"):
    return {
        "partner_id": "partner-acme",
        "external_event_id": "acme-evt-100",
        "title": "Acme Live",
        "category": "Music",
        "venue": venue,
        "city": "Bengaluru",
        "date": datetime.now(timezone.utc).isoformat(),
        "price": price,
        "tiers": [{"name": "VIP", "price": price, "total_seats": 20}],
    }


def test_partner_webhook_rejects_invalid_signature(client):
    response = client.post("/api/feeds/partner-webhook", json=catalog_payload(), headers={"X-Partner-Signature": "bad"})
    assert response.status_code == 401


def test_partner_webhook_upserts_event_and_logs_sync(client):
    payload = catalog_payload()
    signature, body = sign(payload)
    response = client.post("/api/feeds/partner-webhook", content=body, headers={"Content-Type": "application/json", "X-Partner-Signature": signature})
    assert response.status_code == 200
    first = response.json()
    assert first["created"] is True

    updated = catalog_payload(price=1550, venue="New Arena")
    updated["date"] = "2030-01-01T18:30:00+00:00"
    signature, body = sign(updated)
    response = client.post("/api/feeds/partner-webhook", content=body, headers={"Content-Type": "application/json", "X-Partner-Signature": signature})
    assert response.status_code == 200
    assert response.json()["created"] is False

    events = client.get("/api/events", params={"city": "Bengaluru"}).json()
    matching = [event for event in events if event["title"] == "Acme Live"]
    assert len(matching) == 1
    assert matching[0]["venue"] == "New Arena"
    assert matching[0]["price"] == 1550
    assert matching[0]["tiers"][0]["price"] == 1550
    from app.db.mongodb import get_database
    assert get_database()["feed_sync_logs"].count_documents({"external_event_id": "acme-evt-100"}) == 2


def test_admin_can_run_feed_sync_now(client, monkeypatch):
    admin = login(client, "feed-admin@example.com", "ADMIN")
    async def fake_sync(self):
        return {"synced_count": 3, "updated_count": 2}
    monkeypatch.setattr("app.services.feed_worker.FeedWorker.sync_partner_feeds", fake_sync)
    response = client.post("/api/feeds/sync-now", headers=admin)
    assert response.status_code == 200
    assert response.json()["synced_count"] == 3
    assert response.json()["updated_count"] == 2
    assert "timestamp" in response.json()


def test_catalog_websocket_accepts_connection(client):
    with client.websocket_connect("/ws/catalog") as websocket:
        assert websocket is not None
