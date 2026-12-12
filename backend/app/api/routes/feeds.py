import hashlib
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.api.deps import require_admin
from app.core.config import settings
from app.db.mongodb import get_database
from app.services.feed_worker import FeedWorker, ingest_partner_event

router = APIRouter(prefix="/api/feeds", tags=["Feeds"])


def _valid_signature(body: bytes, signature: str | None) -> bool:
    expected = hmac.new(settings.JWT_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return bool(signature) and hmac.compare_digest(signature, expected)


class PartnerCatalog(BaseModel):
    partner_id: str
    external_event_id: str
    title: str = Field(min_length=1)
    category: str
    venue: str
    city: str
    date: datetime
    price: float = Field(ge=0)
    tiers: list[dict] = Field(default_factory=list)


@router.post("/partner-webhook")
async def partner_webhook(request: Request, x_partner_signature: str | None = Header(None), db=Depends(get_database)):
    body = await request.body()
    if not _valid_signature(body, x_partner_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid partner signature")
    payload = PartnerCatalog.model_validate_json(body).model_dump()
    result, created = ingest_partner_event(payload, db)
    return {**result, "created": created}


@router.post("/sync-now")
async def sync_now(_: dict = Depends(require_admin)):
    counts = await FeedWorker().sync_partner_feeds()
    return {**counts, "timestamp": datetime.now(timezone.utc)}


@router.get("/logs")
def feed_logs(_: dict = Depends(require_admin), db=Depends(get_database)):
    return [{**{key: value for key, value in doc.items() if key != "_id"}, "id": str(doc["_id"])} for doc in db["feed_sync_logs"].find().sort("received_at", -1).limit(100)]
