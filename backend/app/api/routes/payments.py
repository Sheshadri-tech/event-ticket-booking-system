from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4

import hashlib
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from bson import ObjectId

from app.db.mongodb import get_database
from app.api.routes.holds import extend_hold_payment_window
from app.api.deps import get_current_user, require_admin
from app.services.reconciliation import reconcile_webhook, reconciliation_report
from app.services.realtime import user_manager
from app.core.config import settings


router = APIRouter(prefix="/api/payments", tags=["Payments"])


def _valid_webhook_signature(body: bytes, signature: str | None) -> bool:
    expected = hmac.new(settings.JWT_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return bool(signature) and hmac.compare_digest(signature, expected)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UPIInitiateRequest(BaseModel):
    hold_id: str = Field(min_length=1)
    amount: float = Field(gt=0)


class UPISimulationRequest(BaseModel):
    status: Literal["SUCCESS", "FAILED"]


class BINValidationRequest(BaseModel):
    card_number: str


class GiftCardRequest(BaseModel):
    code: str = Field(min_length=1)


class PaymentWebhookRequest(BaseModel):
    gateway_txn_id: str = Field(min_length=1)
    payment_intent_id: str | None = None
    hold_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    event_id: str = Field(min_length=1)
    seat_numbers: list[str] = Field(min_length=1)
    amount: float = Field(ge=0)
    status: Literal["CAPTURED", "FAILED", "PENDING"]
    tier_name: str | None = None
    payment_split: dict = Field(default_factory=dict)
    gift_card_code: str | None = None


BIN_OFFERS = {
    "411111": {"bank_name": "HDFC", "offer_type": "PERCENTAGE", "discount_percent": 15, "max_discount": 300, "flat_discount": 0},
    "522222": {"bank_name": "ICICI", "offer_type": "PERCENTAGE", "discount_percent": 10, "max_discount": 200, "flat_discount": 0},
    "607000": {"bank_name": "RuPay", "offer_type": "FLAT", "discount_percent": 0, "max_discount": 0, "flat_discount": 100},
}

GIFT_CARD_STARTING_BALANCES = {"GIFT500": 500.0, "EVENT250": 250.0}


def get_bin_offer(card_number: str | None) -> dict | None:
    if not card_number:
        return None
    return BIN_OFFERS.get("".join(ch for ch in card_number if ch.isdigit())[:6])


def get_gift_card(db, code: str | None) -> dict | None:
    normalized = (code or "").strip().upper()
    if normalized not in GIFT_CARD_STARTING_BALANCES:
        return None
    card = db["gift_cards"].find_one({"code": normalized})
    if card:
        return card
    db["gift_cards"].insert_one({"code": normalized, "balance": GIFT_CARD_STARTING_BALANCES[normalized]})
    return db["gift_cards"].find_one({"code": normalized})


def _bin_response(offer: dict | None) -> dict:
    return {"eligible": bool(offer), **(offer or {"bank_name": None, "offer_type": None, "discount_percent": 0, "max_discount": 0, "flat_discount": 0})}


def _serialise_refund(refund: dict) -> dict:
    return {**{key: value for key, value in refund.items() if key != "_id"}, "id": str(refund["_id"])}


def _payment_response(payment: dict) -> dict:
    return {
        "payment_intent_id": payment["payment_intent_id"],
        "hold_id": payment["hold_id"],
        "amount": payment["amount"],
        "upi_intent_url": payment["upi_intent_url"],
        "gpay_url": payment["gpay_url"],
        "phonepe_url": payment["phonepe_url"],
        "paytm_url": payment["paytm_url"],
        "expires_at": payment["expires_at"],
        "status": payment["status"],
    }


def _upi_app_urls(payment_intent_id: str, amount: float) -> dict:
    params = f"pa=eventpass@upi&pn=EventPass&tr={payment_intent_id}&am={amount:.2f}&cu=INR"
    return {
        "upi_intent_url": f"upi://pay?{params}",
        "gpay_url": f"tez://upi/pay?{params}",
        "phonepe_url": f"phonepe://pay?{params}",
        "paytm_url": f"paytmmp://pay?{params}",
    }


def _serialise_push_booking(booking: dict) -> dict:
    serialised = {}
    for key, value in booking.items():
        if key == "_id" or isinstance(value, ObjectId):
            serialised[key] = str(value)
        elif isinstance(value, datetime):
            serialised[key] = value.isoformat()
        else:
            serialised[key] = value
    serialised["id"] = str(booking["_id"])
    return serialised


def _broadcast_payment_status(db, payload: dict, result: dict):
    payment_intent_id = payload.get("payment_intent_id") or payload.get("gateway_txn_id")
    if result.get("status") in ("AUTO_REFUND", "AUTO_REFUNDED"):
        status_name = "AUTO_REFUNDED"
        booking = None
    else:
        status_name = "CONFIRMED"
        try:
            booking_doc = db["bookings"].find_one({"_id": ObjectId(result["booking_id"])}) if result.get("booking_id") else None
        except Exception:
            booking_doc = None
        booking = _serialise_push_booking(booking_doc) if booking_doc else None
    user_manager.broadcast(payload["user_id"], {
        "type": "PAYMENT_STATUS",
        "status": status_name,
        "booking": booking,
        "payment_intent_id": payment_intent_id,
    })


def _get_payment(payment_intent_id: str, db):
    payment = db["payment_intents"].find_one({"payment_intent_id": payment_intent_id})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment intent not found")
    return payment


@router.post("/validate-bin")
def validate_bin(payload: BINValidationRequest):
    digits = "".join(ch for ch in payload.card_number if ch.isdigit())
    if len(digits) < 6:
        raise HTTPException(status_code=400, detail="Card number must contain at least 6 digits")
    return _bin_response(get_bin_offer(digits))


@router.post("/gift-cards/redeem-check")
def redeem_check_gift_card(payload: GiftCardRequest, db=Depends(get_database)):
    code = payload.code.strip().upper()
    card = get_gift_card(db, code)
    return {"valid": bool(card), "code": code, "available_balance": round(float(card["balance"]), 2) if card else 0}


@router.post("/webhook")
async def payment_webhook(request: Request, x_webhook_signature: str | None = Header(None), db=Depends(get_database)):
    body = await request.body()
    if not _valid_webhook_signature(body, x_webhook_signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    payload = PaymentWebhookRequest.model_validate_json(body)
    payload_data = payload.model_dump()
    result = reconcile_webhook(db, payload_data)
    if payload.status == "CAPTURED":
        _broadcast_payment_status(db, payload_data, result)
    return result


@router.get("/reconciliation")
def get_reconciliation(db=Depends(get_database), _: dict = Depends(require_admin)):
    return reconciliation_report(db)


@router.get("/refunds/me")
def get_my_refunds(db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    return [_serialise_refund(refund) for refund in db["refunds"].find({"user_id": current_user["id"], "status": "AUTO_REFUNDED"}).sort("created_at", -1)]


@router.post("/upi/initiate", status_code=status.HTTP_201_CREATED)
def initiate_upi_payment(payload: UPIInitiateRequest, db=Depends(get_database)):
    try:
        hold = extend_hold_payment_window(db, payload.hold_id)
    except HTTPException as error:
        if error.status_code == 410:
            raise
        if error.status_code not in (400, 404):
            raise
        hold = None
    payment_intent_id = uuid4().hex
    expires_at = _utc_now() + timedelta(minutes=10)
    amount = round(payload.amount, 2)
    app_urls = _upi_app_urls(payment_intent_id, amount)
    payment = {
        "payment_intent_id": payment_intent_id,
        "hold_id": payload.hold_id,
        "amount": amount,
        **app_urls,
        "user_id": hold.get("user_id") if hold else None,
        "event_id": hold.get("event_id") if hold else None,
        "seat_numbers": hold.get("seat_numbers", []) if hold else [],
        "tier_name": hold.get("tier_name") if hold else None,
        "expires_at": expires_at,
        "status": "PENDING",
        "created_at": _utc_now(),
    }
    db["payment_intents"].insert_one(payment)
    return _payment_response(payment)


@router.get("/{payment_intent_id}/status")
def get_upi_payment_status(payment_intent_id: str, db=Depends(get_database)):
    return _payment_response(_get_payment(payment_intent_id, db))


@router.post("/{payment_intent_id}/simulate-upi")
def simulate_upi_payment(payment_intent_id: str, payload: UPISimulationRequest, db=Depends(get_database)):
    payment = _get_payment(payment_intent_id, db)
    if payment["status"] == "PENDING":
        db["payment_intents"].update_one(
            {"payment_intent_id": payment_intent_id},
            {"$set": {"status": payload.status, "updated_at": _utc_now()}},
        )
        payment["status"] = payload.status
        if payload.status == "SUCCESS":
            hold = db["seat_holds"].find_one({"_id": ObjectId(payment["hold_id"])}) if ObjectId.is_valid(payment["hold_id"]) else None
            if hold:
                webhook_payload = {
                    "gateway_txn_id": payment_intent_id,
                    "payment_intent_id": payment_intent_id,
                    "hold_id": payment["hold_id"],
                    "user_id": hold["user_id"],
                    "event_id": hold["event_id"],
                    "seat_numbers": hold.get("seat_numbers", []),
                    "amount": payment["amount"],
                    "status": "CAPTURED",
                    "tier_name": hold.get("tier_name"),
                }
                result = reconcile_webhook(db, webhook_payload)
                _broadcast_payment_status(db, webhook_payload, result)
    return _payment_response(payment)
