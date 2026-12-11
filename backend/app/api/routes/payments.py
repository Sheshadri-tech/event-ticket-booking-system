from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db.mongodb import get_database


router = APIRouter(prefix="/api/payments", tags=["Payments"])


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UPIInitiateRequest(BaseModel):
    hold_id: str = Field(min_length=1)
    amount: float = Field(gt=0)


class UPISimulationRequest(BaseModel):
    status: Literal["SUCCESS", "FAILED"]


def _payment_response(payment: dict) -> dict:
    return {
        "payment_intent_id": payment["payment_intent_id"],
        "hold_id": payment["hold_id"],
        "amount": payment["amount"],
        "upi_intent_url": payment["upi_intent_url"],
        "expires_at": payment["expires_at"],
        "status": payment["status"],
    }


def _get_payment(payment_intent_id: str, db):
    payment = db["payment_intents"].find_one({"payment_intent_id": payment_intent_id})
    if not payment:
        raise HTTPException(status_code=404, detail="Payment intent not found")
    return payment


@router.post("/upi/initiate", status_code=status.HTTP_201_CREATED)
def initiate_upi_payment(payload: UPIInitiateRequest, db=Depends(get_database)):
    payment_intent_id = uuid4().hex
    expires_at = _utc_now() + timedelta(minutes=10)
    amount = round(payload.amount, 2)
    payment = {
        "payment_intent_id": payment_intent_id,
        "hold_id": payload.hold_id,
        "amount": amount,
        "upi_intent_url": (
            f"upi://pay?pa=eventpass@upi&pn=EventPass&tr={payment_intent_id}"
            f"&am={amount:.2f}&cu=INR"
        ),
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
    return _payment_response(payment)
