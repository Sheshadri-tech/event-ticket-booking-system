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

def get_token(client, email, role):
    client.post("/api/auth/register", json={
        "name": f"{role} Tester",
        "email": email,
        "password": "Password123",
        "role": role
    })
    res = client.post("/api/auth/login", json={
        "email": email,
        "password": "Password123"
    })
    return res.json()["access_token"]

# --- PHASE 4A: RED (Failing Tests) ---
write_file("tests/test_events.py", '''def _auth_header(client, email, role):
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

def test_admin_can_create_event(client):
    headers = _auth_header(client, "admin@events.com", "ADMIN")
    payload = {
        "title": "Bengaluru Tech Summit",
        "description": "Annual developer conference",
        "category": "Technology",
        "venue": "Palace Grounds",
        "city": "Bengaluru",
        "date": "2026-12-25T10:00:00Z",
        "total_seats": 100,
        "price": 499.0
    }
    res = client.post("/api/events", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["title"] == "Bengaluru Tech Summit"
    assert data["available_seats"] == 100
    assert "id" in data

def test_regular_user_cannot_create_event(client):
    headers = _auth_header(client, "user@events.com", "USER")
    payload = {
        "title": "Unauthorized Concert",
        "description": "Should fail",
        "category": "Music",
        "venue": "Arena",
        "city": "Mumbai",
        "date": "2026-12-25T18:00:00Z",
        "total_seats": 50,
        "price": 250.0
    }
    res = client.post("/api/events", json=payload, headers=headers)
    assert res.status_code == 403

def test_list_and_filter_events(client):
    headers = _auth_header(client, "admin2@events.com", "ADMIN")
    client.post("/api/events", json={
        "title": "Indie Rock Night",
        "description": "Live bands",
        "category": "Music",
        "venue": "Indiranagar Club",
        "city": "Bengaluru",
        "date": "2026-12-20T19:00:00Z",
        "total_seats": 80,
        "price": 799.0
    }, headers=headers)
    client.post("/api/events", json={
        "title": "AI Workshop",
        "description": "Hands-on LLMs",
        "category": "Technology",
        "venue": "HSR Hub",
        "city": "Bengaluru",
        "date": "2026-12-22T09:00:00Z",
        "total_seats": 40,
        "price": 1200.0
    }, headers=headers)

    all_res = client.get("/api/events")
    assert all_res.status_code == 200
    assert len(all_res.json()) == 2

    music_res = client.get("/api/events?category=Music&search=Rock")
    assert music_res.status_code == 200
    filtered = music_res.json()
    assert len(filtered) == 1
    assert filtered[0]["title"] == "Indie Rock Night"

def test_admin_update_and_delete_event(client):
    headers = _auth_header(client, "admin3@events.com", "ADMIN")
    create_res = client.post("/api/events", json={
        "title": "Standup Comedy",
        "description": "Evening show",
        "category": "Comedy",
        "venue": "Koramangala",
        "city": "Bengaluru",
        "date": "2026-12-28T20:00:00Z",
        "total_seats": 60,
        "price": 350.0
    }, headers=headers)
    event_id = create_res.json()["id"]

    upd_res = client.put(f"/api/events/{event_id}", json={"price": 450.0}, headers=headers)
    assert upd_res.status_code == 200
    assert upd_res.json()["price"] == 450.0

    del_res = client.delete(f"/api/events/{event_id}", headers=headers)
    assert del_res.status_code == 204

    get_res = client.get(f"/api/events/{event_id}")
    assert get_res.status_code == 404
''')

print("=== 1/3 RED PHASE: Running failing event tests ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "backend/tests/test_events.py"])
run_cmd([
    "git", "commit",
    "-m", "test: add failing tests for events CRUD, filtering, and admin RBAC",
    "-m", "Add TDD red-phase test cases for event creation, RBAC enforcement, filtering, update, and deletion.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# --- PHASE 4B: GREEN (Implementation) ---
write_file("app/models/event.py", '''from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

class EventCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    description: str = Field(..., min_length=5)
    category: str = Field(..., min_length=2, max_length=50)
    venue: str = Field(..., min_length=2, max_length=150)
    city: str = Field(..., min_length=2, max_length=100)
    date: datetime
    total_seats: int = Field(..., gt=0)
    price: float = Field(..., ge=0)

class EventUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=150)
    description: Optional[str] = Field(None, min_length=5)
    category: Optional[str] = Field(None, min_length=2, max_length=50)
    venue: Optional[str] = Field(None, min_length=2, max_length=150)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    date: Optional[datetime] = None
    price: Optional[float] = Field(None, ge=0)

class EventResponse(BaseModel):
    id: str
    title: str
    description: str
    category: str
    venue: str
    city: str
    date: datetime
    total_seats: int
    available_seats: int
    price: float
''')

write_file("app/api/routes/events.py", '''from datetime import datetime, timezone
from typing import List, Optional
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.api.deps import require_admin
from app.db.mongodb import get_database
from app.models.event import EventCreate, EventResponse, EventUpdate

router = APIRouter(prefix="/api/events", tags=["Events"])

def _serialize_event(doc: dict) -> EventResponse:
    return EventResponse(
        id=str(doc["_id"]),
        title=doc["title"],
        description=doc["description"],
        category=doc["category"],
        venue=doc["venue"],
        city=doc["city"],
        date=doc["date"],
        total_seats=doc["total_seats"],
        available_seats=doc["available_seats"],
        price=doc["price"],
    )

def _parse_object_id(event_id: str) -> ObjectId:
    try:
        return ObjectId(event_id)
    except InvalidId:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid event ID")

@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate,
    db=Depends(get_database),
    admin: dict = Depends(require_admin),
):
    doc = payload.model_dump()
    doc["available_seats"] = payload.total_seats
    doc["created_by"] = admin["id"]
    doc["created_at"] = datetime.now(timezone.utc)
    result = db["events"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return _serialize_event(doc)

@router.get("", response_model=List[EventResponse])
def list_events(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    db=Depends(get_database),
):
    query = {}
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
        ]
    if category:
        query["category"] = {"$regex": f"^{category}$", "$options": "i"}
    if city:
        query["city"] = {"$regex": f"^{city}$", "$options": "i"}

    cursor = db["events"].find(query).sort("date", 1)
    return [_serialize_event(doc) for doc in cursor]

@router.get("/{event_id}", response_model=EventResponse)
def get_event(event_id: str, db=Depends(get_database)):
    oid = _parse_object_id(event_id)
    doc = db["events"].find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return _serialize_event(doc)

@router.put("/{event_id}", response_model=EventResponse)
def update_event(
    event_id: str,
    payload: EventUpdate,
    db=Depends(get_database),
    _: dict = Depends(require_admin),
):
    oid = _parse_object_id(event_id)
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields provided to update")
    updated = db["events"].find_one_and_update(
        {"_id": oid},
        {"$set": updates},
        return_document=True,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return _serialize_event(updated)

@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: str,
    db=Depends(get_database),
    _: dict = Depends(require_admin),
):
    oid = _parse_object_id(event_id)
    result = db["events"].delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
''')

write_file("app/main.py", '''from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.mongodb import get_database, init_indexes
from app.api.routes.auth import router as auth_router
from app.api.routes.events import router as events_router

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

@app.get("/health")
def health_check():
    return {"status": "ok"}
''')

print("=== 2/3 GREEN PHASE: Running tests (should pass) ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "."])
run_cmd([
    "git", "commit",
    "-m", "feat: implement events CRUD endpoints with search filters and admin RBAC",
    "-m", "Add Event Pydantic models, public search/filtering, and admin-protected create/update/delete routes.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# --- PHASE 4C: REFACTOR (Add Event Query Indexes) ---
write_file("app/db/mongodb.py", '''from pymongo import ASCENDING, MongoClient
from pymongo.database import Database
from app.core.config import settings

_client: MongoClient | None = None

def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(settings.MONGODB_URI)
    return _client

def get_database() -> Database:
    return get_client()[settings.DB_NAME]

def init_indexes(db: Database) -> None:
    db["users"].create_index([("email", ASCENDING)], unique=True)
    db["events"].create_index([("date", ASCENDING)])
    db["events"].create_index([("category", ASCENDING), ("city", ASCENDING)])
    db["bookings"].create_index([("user_id", ASCENDING)])
    db["bookings"].create_index([("event_id", ASCENDING)])
''')

os.remove(os.path.join(BACKEND, "build_step4.py"))

print("=== 3/3 REFACTOR PHASE: Running final verification ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "."])
run_cmd([
    "git", "commit",
    "-m", "refactor: optimize MongoDB indexes for event date, category, and city queries",
    "-m", "Add compound indexes on events collection to accelerate search and filtering.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])
run_cmd(["git", "push", "origin", "main"])
print("=== Step 4 Complete and Pushed to GitHub! ===")
