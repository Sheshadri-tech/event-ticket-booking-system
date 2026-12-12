import hashlib
import json

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError


def request_fingerprint(payload) -> str:
    value = payload.model_dump(mode="json") if hasattr(payload, "model_dump") else payload
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def begin_request(db, user_id: str, key: str | None, payload) -> dict | None:
    if not key:
        return None
    fingerprint = request_fingerprint(payload)
    identity = {"user_id": user_id, "key": key}
    existing = db["idempotency_keys"].find_one(identity)
    if existing:
        if existing["fingerprint"] != fingerprint:
            raise HTTPException(status_code=409, detail="Idempotency-Key was already used with a different payload")
        if existing.get("status") == "COMPLETED":
            return existing["response"]
        raise HTTPException(status_code=409, detail="An identical request is already being processed")
    try:
        db["idempotency_keys"].insert_one({**identity, "fingerprint": fingerprint, "status": "PROCESSING"})
    except DuplicateKeyError:
        return begin_request(db, user_id, key, payload)
    return None


def complete_request(db, user_id: str, key: str | None, payload, response: dict) -> None:
    if key:
        db["idempotency_keys"].update_one(
            {"user_id": user_id, "key": key, "fingerprint": request_fingerprint(payload)},
            {"$set": {"status": "COMPLETED", "response": response}},
        )
