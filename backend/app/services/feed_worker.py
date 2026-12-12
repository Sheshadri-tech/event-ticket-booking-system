import asyncio
import os
from datetime import datetime, timezone

import httpx

from app.db.mongodb import get_database
from app.services.realtime import catalog_manager


def ingest_partner_event(payload: dict, db=None) -> tuple[dict, bool]:
    db = db or get_database()
    identity = {"partner_id": payload["partner_id"], "external_event_id": payload["external_event_id"]}
    existing = db["events"].find_one(identity)
    tiers = []
    for tier in payload.get("tiers", []):
        item = dict(tier)
        item.setdefault("total_seats", 0)
        if existing:
            old = next((value for value in existing.get("tiers", []) if value.get("name") == item.get("name")), {})
            item["available_seats"] = old.get("available_seats", item["total_seats"])
        else:
            item["available_seats"] = item.get("available_seats", item["total_seats"])
        tiers.append(item)
    total_seats = sum(item.get("total_seats", 0) for item in tiers) or 100
    available_seats = existing.get("available_seats", total_seats) if existing else total_seats
    values = {
        **identity,
        "title": payload["title"], "description": payload.get("description", "Partner event"),
        "category": payload["category"], "venue": payload["venue"], "city": payload["city"],
        "date": payload["date"], "price": payload["price"], "tiers": tiers,
        "total_seats": total_seats, "available_seats": available_seats,
        "delivery_mode": payload.get("delivery_mode", "BOTH"), "updated_at": datetime.now(timezone.utc),
    }
    created_at = existing.get("created_at", values["updated_at"]) if existing else values["updated_at"]
    if not existing:
        values["created_at"] = created_at
    result = db["events"].update_one(identity, {"$set": values, "$setOnInsert": {"created_at": created_at}}, upsert=True)
    created = result.upserted_id is not None
    event = db["events"].find_one(identity)
    db["feed_sync_logs"].insert_one({**identity, "status": "CREATED" if created else "UPDATED", "event_id": str(event["_id"]), "created": created, "received_at": datetime.now(timezone.utc)})
    catalog_manager.broadcast("catalog", {"type": "CATALOG_UPDATED", "event_id": str(event["_id"]), "created": created})
    return {"event_id": str(event["_id"]), "external_event_id": payload["external_event_id"]}, created


class FeedWorker:
    def __init__(self, db=None):
        self.db = db or get_database()

    async def sync_partner_feeds(self) -> dict:
        urls = [url.strip() for url in os.getenv("PARTNER_FEED_URLS", "").split(",") if url.strip()]
        synced_count = updated_count = 0
        async with httpx.AsyncClient(timeout=15) as client:
            for url in urls:
                response = await client.get(url)
                response.raise_for_status()
                payloads = response.json()
                if isinstance(payloads, dict):
                    payloads = payloads.get("events", [payloads])
                for payload in payloads:
                    _, created = ingest_partner_event(payload, self.db)
                    synced_count += 1
                    updated_count += int(not created)
        return {"synced_count": synced_count, "updated_count": updated_count}

    async def run(self, interval: int = 300):
        while True:
            try:
                await self.sync_partner_feeds()
            except Exception:
                pass
            await asyncio.sleep(interval)
