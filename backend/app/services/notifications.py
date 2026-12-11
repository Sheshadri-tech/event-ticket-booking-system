from datetime import datetime, timezone

def create_notification(db, user_id: str, notification_type: str, title: str, message: str, data: dict | None = None):
    doc = {
        "user_id": user_id,
        "type": notification_type,
        "title": title,
        "message": message,
        "data": data or {},
        "read": False,
        "created_at": datetime.now(timezone.utc),
    }
    result = db["notifications"].insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc
