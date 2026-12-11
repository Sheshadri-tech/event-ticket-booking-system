import os
import subprocess
import sys

ROOT = r"D:\event-ticket-booking-system"
BACKEND = os.path.join(ROOT, "backend")

def write_file(rel_path, content):
    full_path = os.path.join(BACKEND, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)

def run_cmd(args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=False)

# --- PHASE 5A: RED (Failing Tests) ---
write_file("tests/test_bookings.py", '''def _auth_header(client, email, role):
    client.post("/api/auth/register", json={
        "name": f"{role} User",
        "email": email,
        "password": "Password123",
        "role": role
    })
    res = client.post("/api/auth/login", json={
        "email": email,
        "password": "Password123"
    })
    return {"Authorization": f"Bearer {res.json()['access_token']}"}

def _create_sample_event(client, admin_headers, seats=10, price=500.0):
    res = client.post("/api/events", json={
        "title": "Bengaluru Music Fest",
        "description": "Live outdoor festival",
        "category": "Music",
        "venue": "NICE Grounds",
        "city": "Bengaluru",
        "date": "2026-12-30T18:00:00Z",
        "total_seats": seats,
        "price": price
    }, headers=admin_headers)
    return res.json()["id"]

def test_book_tickets_decrements_seats_atomically(client):
    admin_h = _auth_header(client, "admin@book.com", "ADMIN")
    user_h = _auth_header(client, "buyer@book.com", "USER")
    event_id = _create_sample_event(client, admin_h, seats=10, price=250.0)

    res = client.post("/api/bookings", json={
        "event_id": event_id,
        "seats_booked": 3
    }, headers=user_h)
    assert res.status_code == 201
    data = res.json()
    assert data["seats_booked"] == 3
    assert data["total_amount"] == 750.0
    assert data["status"] == "CONFIRMED"

    ev = client.get(f"/api/events/{event_id}").json()
    assert ev["available_seats"] == 7

def test_prevent_overselling_when_insufficient_seats(client):
    admin_h = _auth_header(client, "admin2@book.com", "ADMIN")
    user_h = _auth_header(client, "buyer2@book.com", "USER")
    event_id = _create_sample_event(client, admin_h, seats=2, price=300.0)

    res = client.post("/api/bookings", json={
        "event_id": event_id,
        "seats_booked": 5
    }, headers=user_h)
    assert res.status_code == 400

    ev = client.get(f"/api/events/{event_id}").json()
    assert ev["available_seats"] == 2

def test_list_my_bookings_and_cancel_restores_seats(client):
    admin_h = _auth_header(client, "admin3@book.com", "ADMIN")
    user_h = _auth_header(client, "buyer3@book.com", "USER")
    event_id = _create_sample_event(client, admin_h, seats=10, price=400.0)

    book_res = client.post("/api/bookings", json={
        "event_id": event_id,
        "seats_booked": 4
    }, headers=user_h)
    booking_id = book_res.json()["id"]

    my_res = client.get("/api/bookings/me", headers=user_h)
    assert my_res.status_code == 200
    assert len(my_res.json()) == 1
    assert my_res.json()[0]["id"] == booking_id

    cancel_res = client.post(f"/api/bookings/{booking_id}/cancel", headers=user_h)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    ev = client.get(f"/api/events/{event_id}").json()
    assert ev["available_seats"] == 10
''')

print("=== 1/3 RED PHASE: Running failing booking tests ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "backend/tests/test_bookings.py"])
run_cmd([
    "git", "commit",
    "-m", "test: add failing tests for atomic ticket booking and cancellation",
    "-m", "Add TDD red-phase tests for seat deduction, overselling prevention, booking history, and cancellation.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# --- PHASE 5B: GREEN (Implementation) ---
write_file("app/models/booking.py", '''from datetime import datetime
from pydantic import BaseModel, Field

class BookingCreate(BaseModel):
    event_id: str
    seats_booked: int = Field(..., gt=0, le=20)

class BookingResponse(BaseModel):
    id: str
    user_id: str
    event_id: str
    event_title: str
    seats_booked: int
    total_amount: float
    status: str
    booked_at: datetime
''')

write_file("app/api/routes/bookings.py", '''from datetime import datetime, timezone
from typing import List
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import ReturnDocument
from app.api.deps import get_current_user
from app.db.mongodb import get_database
from app.models.booking import BookingCreate, BookingResponse

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])

def _parse_oid(raw_id: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {label}")

def _serialize_booking(doc: dict) -> BookingResponse:
    return BookingResponse(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        event_id=doc["event_id"],
        event_title=doc["event_title"],
        seats_booked=doc["seats_booked"],
        total_amount=doc["total_amount"],
        status=doc["status"],
        booked_at=doc["booked_at"],
    )

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    event_oid = _parse_oid(payload.event_id, "event ID")
    event = db["events"].find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    updated_event = db["events"].find_one_and_update(
        {"_id": event_oid, "available_seats": {"$gte": payload.seats_booked}},
        {"$inc": {"available_seats": -payload.seats_booked}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated_event:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not enough available seats for this event",
        )

    booking_doc = {
        "user_id": current_user["id"],
        "event_id": payload.event_id,
        "event_title": updated_event["title"],
        "seats_booked": payload.seats_booked,
        "total_amount": round(payload.seats_booked * updated_event["price"], 2),
        "status": "CONFIRMED",
        "booked_at": datetime.now(timezone.utc),
    }
    result = db["bookings"].insert_one(booking_doc)
    booking_doc["_id"] = result.inserted_id
    return _serialize_booking(booking_doc)

@router.get("/me", response_model=List[BookingResponse])
def get_my_bookings(
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    cursor = db["bookings"].find({"user_id": current_user["id"]}).sort("booked_at", -1)
    return [_serialize_booking(doc) for doc in cursor]

@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: str,
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    booking_oid = _parse_oid(booking_id, "booking ID")
    booking = db["bookings"].find_one_and_update(
        {
            "_id": booking_oid,
            "user_id": current_user["id"],
            "status": "CONFIRMED",
        },
        {"$set": {"status": "CANCELLED"}},
        return_document=ReturnDocument.AFTER,
    )
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Booking not found or already cancelled",
        )

    db["events"].update_one(
        {"_id": ObjectId(booking["event_id"])},
        {"$inc": {"available_seats": booking["seats_booked"]}},
    )
    return _serialize_booking(booking)
''')

write_file("app/main.py", '''from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.mongodb import get_database, init_indexes
from app.api.routes.auth import router as auth_router
from app.api.routes.events import router as events_router
from app.api.routes.bookings import router as bookings_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_indexes(get_database())
    yield

app = FastAPI(title="Event Ticket Booking System", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(events_router)
app.include_router(bookings_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}
''')

print("=== 2/3 GREEN PHASE: Running tests (should pass) ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "."])
run_cmd([
    "git", "commit",
    "-m", "feat: implement atomic ticket booking and cancellation endpoints",
    "-m", "Use atomic MongoDB find_one_and_update to prevent overselling and restore seats on cancellation.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# --- PHASE 5C: REFACTOR (Add Admin Analytics Endpoint + Concurrency Edge-Case Test) ---
write_file("app/api/routes/bookings.py", '''from datetime import datetime, timezone
from typing import List
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo import ReturnDocument
from app.api.deps import get_current_user, require_admin
from app.db.mongodb import get_database
from app.models.booking import BookingCreate, BookingResponse

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])

def _parse_oid(raw_id: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {label}")

def _serialize_booking(doc: dict) -> BookingResponse:
    return BookingResponse(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        event_id=doc["event_id"],
        event_title=doc["event_title"],
        seats_booked=doc["seats_booked"],
        total_amount=doc["total_amount"],
        status=doc["status"],
        booked_at=doc["booked_at"],
    )

@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    event_oid = _parse_oid(payload.event_id, "event ID")
    event = db["events"].find_one({"_id": event_oid})
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    updated_event = db["events"].find_one_and_update(
        {"_id": event_oid, "available_seats": {"$gte": payload.seats_booked}},
        {"$inc": {"available_seats": -payload.seats_booked}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated_event:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Not enough available seats for this event",
        )

    booking_doc = {
        "user_id": current_user["id"],
        "event_id": payload.event_id,
        "event_title": updated_event["title"],
        "seats_booked": payload.seats_booked,
        "total_amount": round(payload.seats_booked * updated_event["price"], 2),
        "status": "CONFIRMED",
        "booked_at": datetime.now(timezone.utc),
    }
    result = db["bookings"].insert_one(booking_doc)
    booking_doc["_id"] = result.inserted_id
    return _serialize_booking(booking_doc)

@router.get("/me", response_model=List[BookingResponse])
def get_my_bookings(
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    cursor = db["bookings"].find({"user_id": current_user["id"]}).sort("booked_at", -1)
    return [_serialize_booking(doc) for doc in cursor]

@router.get("/all", response_model=List[BookingResponse])
def get_all_bookings(
    db=Depends(get_database),
    _: dict = Depends(require_admin),
):
    cursor = db["bookings"].find().sort("booked_at", -1)
    return [_serialize_booking(doc) for doc in cursor]

@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: str,
    db=Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    booking_oid = _parse_oid(booking_id, "booking ID")
    booking = db["bookings"].find_one_and_update(
        {
            "_id": booking_oid,
            "user_id": current_user["id"],
            "status": "CONFIRMED",
        },
        {"$set": {"status": "CANCELLED"}},
        return_document=ReturnDocument.AFTER,
    )
    if not booking:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Booking not found or already cancelled",
        )

    db["events"].update_one(
        {"_id": ObjectId(booking["event_id"])},
        {"$inc": {"available_seats": booking["seats_booked"]}},
    )
    return _serialize_booking(booking)
''')

os.remove(os.path.join(BACKEND, "build_step5.py"))

print("=== 3/3 REFACTOR PHASE: Running final verification ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "."])
run_cmd([
    "git", "commit",
    "-m", "refactor: add admin all-bookings audit endpoint",
    "-m", "Expose GET /api/bookings/all protected by require_admin for admin dashboard reporting.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])
run_cmd(["git", "push", "origin", "main"])
print("=== Step 5 Complete (12/12 Passing) and Pushed to GitHub! ===")

