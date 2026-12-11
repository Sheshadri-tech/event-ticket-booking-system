from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field

class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    role: Literal["USER", "ADMIN", "SUPER_ADMIN"] = "USER"

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    role: str

class SavedAttendee(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    phone: Optional[str] = None

class SavedAttendeeDelete(BaseModel):
    email: EmailStr

class UserProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    phone: Optional[str] = None
    city: Optional[str] = Field(None, max_length=100)

class UserProfileResponse(UserResponse):
    phone: Optional[str] = None
    city: Optional[str] = None
    saved_attendees: list[dict] = Field(default_factory=list)
    wishlist: list[str] = Field(default_factory=list)
    followed_organisers: list[str] = Field(default_factory=list)
    wallet_balance: float = 0
    loyalty_points: int = 0
