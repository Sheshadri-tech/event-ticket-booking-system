from fastapi import APIRouter, Depends
from app.api.deps import get_current_user
from app.db.mongodb import get_database

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])

def serialize(doc):
    return {"id": str(doc["_id"]), "type": doc.get("type"), "title": doc.get("title"), "message": doc.get("message"), "data": doc.get("data", {}), "read": doc.get("read", False), "created_at": doc.get("created_at")}

@router.get("/me")
def get_notifications(db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    return [serialize(doc) for doc in db["notifications"].find({"user_id": current_user["id"]}).sort("created_at", -1)]

@router.patch("/read-all")
def read_all(db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    result = db["notifications"].update_many({"user_id": current_user["id"], "read": False}, {"$set": {"read": True}})
    return {"updated": result.modified_count}
