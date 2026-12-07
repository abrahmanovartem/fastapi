"""Схемы запросов и ответов API."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

# ---------- пользователи ----------


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=100)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = ""
    role: str = "passenger"  # passenger | driver


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserRead(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    phone: str
    role: str
    status: str
    rating_avg: float
    rating_count: int
    created_at: datetime


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None


class StatusUpdate(BaseModel):
    status: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


# ---------- документы водителя ----------


class DocumentIn(BaseModel):
    passport: str = Field(min_length=4, max_length=40)
    license_no: str = Field(min_length=4, max_length=40)
    car_model: str = Field(min_length=2, max_length=80)
    car_plate: str = Field(min_length=4, max_length=20)


class DocumentVerify(BaseModel):
    status: str  # approved | rejected
    comment: str = ""


class DocumentRead(BaseModel):
    id: int
    user_id: int
    passport: str
    license_no: str
    car_model: str
    car_plate: str
    status: str
    comment: str
    created_at: datetime


# ---------- поездки ----------


class TripIn(BaseModel):
    from_city: str = Field(min_length=2, max_length=80)
    from_addr: str = ""
    to_city: str = Field(min_length=2, max_length=80)
    to_addr: str = ""
    departure_at: datetime
    seats_total: int = Field(default=3, ge=1, le=8)
    price: int = Field(default=0, ge=0)
    distance_km: int = Field(default=0, ge=0)
    waypoints: str = ""
    comment: str = ""


class TripUpdate(BaseModel):
    from_addr: Optional[str] = None
    to_addr: Optional[str] = None
    departure_at: Optional[datetime] = None
    price: Optional[int] = None
    waypoints: Optional[str] = None
    comment: Optional[str] = None


class TripRead(BaseModel):
    id: int
    driver_id: int
    driver_name: str = ""
    driver_rating: float = 0.0
    car: str = ""
    from_city: str
    from_addr: str
    to_city: str
    to_addr: str
    departure_at: datetime
    seats_total: int
    seats_free: int
    price: int
    distance_km: int
    waypoints: str
    comment: str
    status: str
    created_at: datetime


class RouteIn(BaseModel):
    from_city: str
    to_city: str


class RouteOut(BaseModel):
    from_city: str
    to_city: str
    distance_km: int
    duration_min: int
    waypoints: str


# ---------- брони ----------


class BookingIn(BaseModel):
    trip_id: int
    seats: int = Field(default=1, ge=1, le=8)


class BookingStatusIn(BaseModel):
    status: str  # confirmed | cancelled | completed


class BookingRead(BaseModel):
    id: int
    trip_id: int
    passenger_id: int
    seats: int
    total: int
    status: str
    created_at: datetime


# ---------- платежи ----------


class PaymentIn(BaseModel):
    booking_id: int


class CallbackIn(BaseModel):
    event_id: str
    gateway_id: str
    result: str  # success | failed


class PaymentRead(BaseModel):
    id: int
    booking_id: int
    amount: int
    status: str
    gateway_id: str
    created_at: datetime


# ---------- отзывы ----------


class ReviewIn(BaseModel):
    booking_id: int
    rating: int = Field(ge=1, le=5)
    text: str = Field(default="", max_length=500)


class ReviewRead(BaseModel):
    id: int
    trip_id: int
    booking_id: int
    author_id: int
    target_id: int
    rating: int
    text: str
    created_at: datetime


# ---------- диспетчеризация ----------


class DelayIn(BaseModel):
    delayed: bool = True
    comment: str = ""
