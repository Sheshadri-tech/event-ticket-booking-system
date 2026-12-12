import certifi
from pymongo import ASCENDING, MongoClient
from pymongo.database import Database
from app.core.config import settings

_client: MongoClient | None = None

def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(getattr(settings, "MONGO_URI", getattr(settings, "MONGODB_URI", "")), tlsCAFile=certifi.where())
    return _client

def get_database() -> Database:
    return get_client()[settings.DB_NAME]

def init_indexes(db: Database) -> None:
    if "event_code_1" in db["events"].index_information():
        db["events"].drop_index("event_code_1")
    db["users"].create_index([("email", ASCENDING)], unique=True)
    db["events"].create_index([("date", ASCENDING)])
    db["events"].create_index([("category", ASCENDING), ("city", ASCENDING)])
    db["bookings"].create_index([("user_id", ASCENDING)])
    db["bookings"].create_index([("event_id", ASCENDING)])
    db["seat_holds"].create_index("expires_at", expireAfterSeconds=0)
    db["reviews"].create_index([("event_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
    db["waitlists"].create_index([("event_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
    db["events"].create_index([("partner_id", ASCENDING), ("external_event_id", ASCENDING)], unique=True, sparse=True)
    db["idempotency_keys"].create_index([("user_id", ASCENDING), ("key", ASCENDING)], unique=True)
