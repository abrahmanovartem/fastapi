"""К3. Заявки, бронирование, отмена и завершение занятой поездки."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session
from deps import current_user
from models import Booking, Trip, User
from schemas import BookingIn, BookingRead, BookingStatusIn

router = APIRouter(prefix="/api/bookings", tags=["К3. Бронирование"])


def public(b: Booking) -> BookingRead:
    return BookingRead(**b.model_dump())


def _get(session: Session, booking_id: int) -> Booking:
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    return booking


def release_seats(session: Session, booking: Booking) -> None:
    trip = session.get(Trip, booking.trip_id)
    if trip and trip.status != "cancelled":
        trip.seats_free = min(trip.seats_total, trip.seats_free + booking.seats)
        session.add(trip)


@router.post("/", response_model=BookingRead, status_code=status.HTTP_201_CREATED)
def create_booking(
    data: BookingIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if user.role != "passenger":
        raise HTTPException(403, "Бронировать поездку может только пассажир")
    trip = session.get(Trip, data.trip_id)
    if not trip or trip.status not in ("published", "delayed"):
        raise HTTPException(404, "Поездка недоступна для бронирования")
    if trip.driver_id == user.id:
        raise HTTPException(400, "Нельзя бронировать собственную поездку")
    if trip.seats_free < data.seats:
        raise HTTPException(409, "Недостаточно свободных мест")

    booking = Booking(
        trip_id=trip.id,
        passenger_id=user.id,
        seats=data.seats,
        total=trip.price * data.seats,
        status="pending",
    )
    trip.seats_free -= data.seats
    session.add(trip)
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return public(booking)


@router.get("/my", response_model=List[BookingRead])
def my_bookings(
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    rows = session.exec(
        select(Booking).where(Booking.passenger_id == user.id).order_by(Booking.id.desc())
    ).all()
    return [public(b) for b in rows]


@router.patch("/{booking_id}/cancel", response_model=BookingRead)
def cancel_booking(
    booking_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    booking = _get(session, booking_id)
    if booking.passenger_id != user.id:
        raise HTTPException(403, "Отменить бронь может только пассажир")
    if booking.status not in ("pending", "confirmed"):
        raise HTTPException(400, "Эту бронь нельзя отменить")
    release_seats(session, booking)
    booking.status = "cancelled"
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return public(booking)


@router.patch("/{booking_id}/status", response_model=BookingRead)
def set_booking_status(
    booking_id: int,
    data: BookingStatusIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    booking = _get(session, booking_id)
    trip = session.get(Trip, booking.trip_id)
    if not trip or trip.driver_id != user.id:
        raise HTTPException(403, "Статус меняет водитель поездки")
    if data.status not in ("confirmed", "cancelled", "completed"):
        raise HTTPException(400, "Недопустимый статус брони")

    if data.status == "completed" and booking.status != "paid":
        raise HTTPException(400, "Завершить можно только оплаченную бронь")
    if data.status == "cancelled" and booking.status in ("pending", "confirmed"):
        release_seats(session, booking)

    booking.status = data.status
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return public(booking)
