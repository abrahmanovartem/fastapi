"""К3. Бронирование: создание брони, список, отмена, статусы."""
import os
from contextlib import asynccontextmanager
from typing import List

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Field as SField
from sqlmodel import Session, SQLModel, select

from common import current_user, engine, get_json, get_session, init_db, now, patch_json, post_json

TRIPS_URL = os.getenv("TRIPS_URL", "http://127.0.0.1:8102")
ACCOUNTS_URL = os.getenv("ACCOUNTS_URL", "http://127.0.0.1:8101")


class Booking(SQLModel, table=True):
    __tablename__ = "bookings"

    id: int | None = SField(default=None, primary_key=True)
    trip_id: int = SField(index=True)
    passenger_id: int = SField(index=True)
    seats: int = 1
    total: int = 0
    status: str = "pending"
    created_at: str = ""


class BookingIn(BaseModel):
    trip_id: int
    seats: int = Field(default=1, ge=1, le=8)


class BookingStatusIn(BaseModel):
    status: str


router = APIRouter()


def as_public(b: Booking) -> dict:
    return {
        "id": b.id,
        "trip_id": b.trip_id,
        "passenger_id": b.passenger_id,
        "seats": b.seats,
        "total": b.total,
        "status": b.status,
        "created_at": b.created_at,
    }


@router.post("/api/bookings/", status_code=201)
async def create_booking(data: BookingIn, session: Session = Depends(get_session), user: dict = Depends(current_user)):
    if user["role"] != "passenger":
        raise HTTPException(403, "Бронировать может только пассажир")
    trip = await get_json(f"{TRIPS_URL}/internal/trips/{data.trip_id}")
    if not trip or trip["status"] not in ("published", "delayed"):
        raise HTTPException(404, "Поездка недоступна для бронирования")
    if trip["driver_id"] == user["id"]:
        raise HTTPException(400, "Нельзя бронировать собственную поездку")
    if trip["seats_free"] < data.seats:
        raise HTTPException(409, "Недостаточно свободных мест")

    await post_json(f"{TRIPS_URL}/internal/trips/{data.trip_id}/seats", json={"delta": data.seats})
    booking = Booking(
        trip_id=data.trip_id,
        passenger_id=user["id"],
        seats=data.seats,
        total=trip["price"] * data.seats,
        status="pending",
        created_at=now().isoformat(),
    )
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return as_public(booking)


@router.get("/api/bookings/my", response_model=List[dict])
def my_bookings(session: Session = Depends(get_session), user: dict = Depends(current_user)):
    rows = session.exec(
        select(Booking).where(Booking.passenger_id == user["id"]).order_by(Booking.id.desc())
    ).all()
    return [as_public(b) for b in rows]


async def release_seats(booking: Booking) -> None:
    trip = await get_json(f"{TRIPS_URL}/internal/trips/{booking.trip_id}")
    if trip and trip["status"] != "cancelled":
        await post_json(
            f"{TRIPS_URL}/internal/trips/{booking.trip_id}/seats", json={"delta": -booking.seats}
        )


@router.get("/api/bookings/trip/{trip_id}", response_model=List[dict])
async def trip_bookings(
    trip_id: int,
    session: Session = Depends(get_session),
    user: dict = Depends(current_user),
):
    """Брони на поездку: водитель видит заявки на свои поездки."""
    trip = await get_json(f"{TRIPS_URL}/internal/trips/{trip_id}")
    if not trip:
        raise HTTPException(404, "Поездка не найдена")
    if trip["driver_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "Заявки видит водитель поездки")
    rows = session.exec(
        select(Booking).where(Booking.trip_id == trip_id).order_by(Booking.id)
    ).all()
    result = []
    for booking in rows:
        item = as_public(booking)
        try:
            passenger = await get_json(f"{ACCOUNTS_URL}/internal/users/{booking.passenger_id}")
            item["passenger_name"] = passenger.get("full_name", "")
        except Exception:
            item["passenger_name"] = ""
        result.append(item)
    return result


@router.patch("/api/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: int, session: Session = Depends(get_session), user: dict = Depends(current_user)):
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    if booking.passenger_id != user["id"]:
        raise HTTPException(403, "Отменить может только пассажир брони")
    if booking.status not in ("pending", "confirmed"):
        raise HTTPException(400, "Эту бронь нельзя отменить")
    await release_seats(booking)
    booking.status = "cancelled"
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return as_public(booking)


@router.patch("/api/bookings/{booking_id}/status")
async def set_status(
    booking_id: int, data: BookingStatusIn, session: Session = Depends(get_session), user: dict = Depends(current_user)
):
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    trip = await get_json(f"{TRIPS_URL}/internal/trips/{booking.trip_id}")
    if not trip or trip["driver_id"] != user["id"]:
        raise HTTPException(403, "Статус меняет водитель поездки")
    if data.status not in ("confirmed", "cancelled", "completed"):
        raise HTTPException(400, "Недопустимый статус брони")
    if data.status == "completed" and booking.status != "paid":
        raise HTTPException(400, "Завершить можно только оплаченную бронь")
    if data.status == "cancelled" and booking.status in ("pending", "confirmed"):
        await release_seats(booking)
    booking.status = data.status
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return as_public(booking)


# ---------------- внутренние операции ----------------
@router.get("/internal/bookings")
def internal_list(passenger_id: int, session: Session = Depends(get_session)):
    rows = session.exec(
        select(Booking).where(Booking.passenger_id == passenger_id).order_by(Booking.id.desc())
    ).all()
    return [as_public(b) for b in rows]


@router.get("/internal/bookings/{booking_id}")
def internal_booking(booking_id: int, session: Session = Depends(get_session)):
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    return as_public(booking)


@router.post("/internal/bookings/{booking_id}/status")
def internal_status(booking_id: int, data: BookingStatusIn, session: Session = Depends(get_session)):
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    booking.status = data.status
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return as_public(booking)


def seed() -> None:
    with Session(engine) as session:
        if session.exec(select(Booking)).first():
            return
        session.add(Booking(
            trip_id=1, passenger_id=4, seats=1, total=300,
            status="confirmed", created_at=now().isoformat(),
        ))
        session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed()
    yield


app = FastAPI(title="Попутъ. К3. Бронирование", lifespan=lifespan)
app.include_router(router)

