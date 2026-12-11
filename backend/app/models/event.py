from datetime import datetime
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
