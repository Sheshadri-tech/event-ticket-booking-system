from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError
from app.db.mongodb import get_database
from app.models.user import UserLogin, UserRegister, UserResponse
from app.core.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db=Depends(get_database)):
    email = payload.email.lower()
    if db["users"].find_one({"email": email}):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )
    user_doc = {
        "name": payload.name,
        "email": email,
        "password": hash_password(payload.password),
        "role": payload.role,
        "phone": None,
        "city": None,
        "saved_attendees": [],
        "wishlist": [],
        "followed_organisers": [],
        "wallet_balance": 0.0,
        "loyalty_points": 0,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = db["users"].insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )
    return UserResponse(
        id=str(result.inserted_id),
        name=user_doc["name"],
        email=user_doc["email"],
        role=user_doc["role"],
    )

@router.post("/login")
def login(payload: UserLogin, db=Depends(get_database)):
    user = db["users"].find_one({"email": payload.email.lower()})
    if not user or not verify_password(payload.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    user_id = str(user["_id"])
    token = create_access_token({"sub": user_id, "role": user["role"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
        },
    }
