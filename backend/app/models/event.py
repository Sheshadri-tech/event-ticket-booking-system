from datetime import datetime
from typing import Optional, Literal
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
    banner_url: Optional[str] = None
    language: Optional[str] = None
    indoor_outdoor: Optional[str] = None
    age_limit: Optional[int] = Field(None, ge=0)
    entry_rule: Literal["All", "Couple", "Family"] = "All"
    refund_policy: Optional[str] = None
    lineup: list[dict] = Field(default_factory=list)
    schedule: list[dict] = Field(default_factory=list)
    faqs: list[dict] = Field(default_factory=list)
    tiers: list[dict] = Field(default_factory=list)
    addons: list[dict] = Field(default_factory=list)
    delivery_mode: Literal["M_TICKET", "BOX_OFFICE_PICKUP", "BOTH"] = "BOTH"

class EventUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=150)
    description: Optional[str] = Field(None, min_length=5)
    category: Optional[str] = Field(None, min_length=2, max_length=50)
    venue: Optional[str] = Field(None, min_length=2, max_length=150)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    date: Optional[datetime] = None
    price: Optional[float] = Field(None, ge=0)
    banner_url: Optional[str] = None
    language: Optional[str] = None
    indoor_outdoor: Optional[str] = None
    age_limit: Optional[int] = Field(None, ge=0)
    entry_rule: Optional[Literal["All", "Couple", "Family"]] = None
    refund_policy: Optional[str] = None
    lineup: Optional[list[dict]] = None
    schedule: Optional[list[dict]] = None
    faqs: Optional[list[dict]] = None
    tiers: Optional[list[dict]] = None
    addons: Optional[list[dict]] = None
    delivery_mode: Optional[Literal["M_TICKET", "BOX_OFFICE_PICKUP", "BOTH"]]= None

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
    banner_url: Optional[str] = None
    language: Optional[str] = None
    indoor_outdoor: Optional[str] = None
    age_limit: Optional[int] = None
    entry_rule: str = "All"
    refund_policy: Optional[str] = None
    lineup: list[dict] = Field(default_factory=list)
    schedule: list[dict] = Field(default_factory=list)
    faqs: list[dict] = Field(default_factory=list)
    tiers: list[dict] = Field(default_factory=list)
    addons: list[dict] = Field(default_factory=list)
    delivery_mode: Literal["M_TICKET", "BOX_OFFICE_PICKUP", "BOTH"] = "BOTH"

class ReviewCreate(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=1, max_length=2000)

class ReviewResponse(ReviewCreate):
    id: str
    user_name: str
    created_at: datetime
