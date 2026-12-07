"""Таблицы базы данных (SQLModel)."""
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True, max_length=120)
    password_hash: str
    full_name: str = Field(max_length=120)
    phone: str = Field(default="", max_length=30)
    role: str = Field(default="passenger")  # passenger | driver | dispatcher | admin
    status: str = Field(default="active")   # active | blocked
    rating_avg: float = 0.0
    rating_count: int = 0
    created_at: datetime = Field(default_factory=now)


class Token(SQLModel, table=True):
    __tablename__ = "tokens"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    token_hash: str = Field(index=True, unique=True)
    created_at: datetime = Field(default_factory=now)


class DriverDocument(SQLModel, table=True):
    __tablename__ = "driver_documents"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    passport: str = Field(max_length=40)
    license_no: str = Field(max_length=40)
    car_model: str = Field(max_length=80)
    car_plate: str = Field(max_length=20)
    status: str = Field(default="pending")  # pending | approved | rejected
    comment: str = Field(default="", max_length=300)
    created_at: datetime = Field(default_factory=now)


class Trip(SQLModel, table=True):
    __tablename__ = "trips"

    id: Optional[int] = Field(default=None, primary_key=True)
    driver_id: int = Field(foreign_key="users.id", index=True)
    from_city: str = Field(max_length=80, index=True)
    from_addr: str = Field(default="", max_length=160)
    to_city: str = Field(max_length=80, index=True)
    to_addr: str = Field(default="", max_length=160)
    departure_at: datetime
    seats_total: int = 3
    seats_free: int = 3
    price: int = 0
    distance_km: int = 0
    waypoints: str = Field(default="", max_length=300)
    comment: str = Field(default="", max_length=300)
    status: str = Field(default="published")  # published | delayed | cancelled | completed
    created_at: datetime = Field(default_factory=now)


class Booking(SQLModel, table=True):
    __tablename__ = "bookings"

    id: Optional[int] = Field(default=None, primary_key=True)
    trip_id: int = Field(foreign_key="trips.id", index=True)
    passenger_id: int = Field(foreign_key="users.id", index=True)
    seats: int = 1
    total: int = 0
    status: str = Field(default="pending")
    # pending | confirmed | paid | cancelled | completed
    created_at: datetime = Field(default_factory=now)


class Payment(SQLModel, table=True):
    __tablename__ = "payments"

    id: Optional[int] = Field(default=None, primary_key=True)
    booking_id: int = Field(foreign_key="bookings.id", index=True)
    amount: int = 0
    status: str = Field(default="pending")  # pending | success | failed | refunded
    gateway_id: str = Field(index=True, max_length=64)
    created_at: datetime = Field(default_factory=now)


class PaymentEvent(SQLModel, table=True):
    __tablename__ = "payment_events"

    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: str = Field(index=True, unique=True, max_length=64)
    payment_id: int = Field(foreign_key="payments.id")
    result: str = Field(max_length=20)
    created_at: datetime = Field(default_factory=now)


class Review(SQLModel, table=True):
    __tablename__ = "reviews"

    id: Optional[int] = Field(default=None, primary_key=True)
    trip_id: int = Field(foreign_key="trips.id", index=True)
    booking_id: int = Field(foreign_key="bookings.id", index=True)
    author_id: int = Field(foreign_key="users.id", index=True)
    target_id: int = Field(foreign_key="users.id", index=True)
    rating: int = 5
    text: str = Field(default="", max_length=500)
    created_at: datetime = Field(default_factory=now)
