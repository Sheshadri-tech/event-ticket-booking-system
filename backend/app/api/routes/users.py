from fastapi import APIRouter, Depends, HTTPException, status
from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from app.api.deps import get_current_user
from app.db.mongodb import get_database
from app.models.user import SavedAttendee, SavedAttendeeDelete, UserProfileResponse, UserProfileUpdate

router = APIRouter(prefix="/api/users", tags=["Users"])

def profile(doc: dict) -> UserProfileResponse:
    return UserProfileResponse(
        id=str(doc["_id"]), name=doc["name"], email=doc["email"], role=doc["role"],
        phone=doc.get("phone"), city=doc.get("city"),
        saved_attendees=doc.get("saved_attendees", []), wishlist=doc.get("wishlist", []),
        followed_organisers=doc.get("followed_organisers", []),
        wallet_balance=float(doc.get("wallet_balance", 0)), loyalty_points=int(doc.get("loyalty_points", 0)),
    )

@router.get("/me", response_model=UserProfileResponse)
def get_profile(current_user: dict = Depends(get_current_user)):
    return profile(current_user)

@router.put("/me", response_model=UserProfileResponse)
def update_profile(payload: UserProfileUpdate, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    updates = {key: value for key, value in payload.model_dump().items() if value is not None}
    if updates:
        updated = db["users"].find_one_and_update({"_id": current_user["_id"]}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    else:
        updated = current_user
    return profile(updated)

@router.post("/me/saved-attendees", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
def add_saved_attendee(payload: SavedAttendee, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    updated = db["users"].find_one_and_update(
        {"_id": current_user["_id"], "saved_attendees.email": {"$ne": payload.email.lower()}},
        {"$push": {"saved_attendees": {**payload.model_dump(), "email": payload.email.lower()}}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(status_code=409, detail="Attendee is already saved")
    return profile(updated)

@router.delete("/me/saved-attendees", response_model=UserProfileResponse)
def delete_saved_attendee(payload: SavedAttendeeDelete, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    updated = db["users"].find_one_and_update(
        {"_id": current_user["_id"]}, {"$pull": {"saved_attendees": {"email": payload.email.lower()}}},
        return_document=ReturnDocument.AFTER,
    )
    return profile(updated or current_user)

@router.post("/me/wishlist/{event_id}", response_model=UserProfileResponse)
def toggle_wishlist(event_id: str, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    try:
        event_oid = ObjectId(event_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid event ID")
    if not db["events"].find_one({"_id": event_oid}):
        raise HTTPException(status_code=404, detail="Event not found")
    wishlist = current_user.get("wishlist", [])
    operation = {"$pull": {"wishlist": event_id}} if event_id in wishlist else {"$addToSet": {"wishlist": event_id}}
    updated = db["users"].find_one_and_update({"_id": current_user["_id"]}, operation, return_document=ReturnDocument.AFTER)
    return profile(updated)

@router.delete("/me/saved-attendees/{email}", response_model=UserProfileResponse)
def delete_saved_attendee_by_path(email: str, db=Depends(get_database), current_user: dict = Depends(get_current_user)):
    updated = db["users"].find_one_and_update({"_id": current_user["_id"]}, {"$pull": {"saved_attendees": {"email": email.lower()}}}, return_document=ReturnDocument.AFTER)
    return profile(updated or current_user)
