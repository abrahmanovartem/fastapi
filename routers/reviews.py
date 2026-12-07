"""К5. Отзывы и рейтинг участников."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session
from deps import current_user
from models import Booking, Review, Trip, User
from schemas import ReviewIn, ReviewRead

router = APIRouter(prefix="/api/reviews", tags=["К5. Отзывы и рейтинг"])


def public(r: Review) -> ReviewRead:
    return ReviewRead(**r.model_dump())


def recalc_rating(session: Session, user_id: int) -> None:
    rows = session.exec(select(Review).where(Review.target_id == user_id)).all()
    user = session.get(User, user_id)
    if not user:
        return
    user.rating_count = len(rows)
    user.rating_avg = round(sum(r.rating for r in rows) / len(rows), 2) if rows else 0.0
    session.add(user)


@router.post("/", response_model=ReviewRead, status_code=status.HTTP_201_CREATED)
def create_review(
    data: ReviewIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    booking = session.get(Booking, data.booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    trip = session.get(Trip, booking.trip_id)
    if not trip:
        raise HTTPException(404, "Поездка не найдена")

    is_passenger = booking.passenger_id == user.id
    is_driver = trip.driver_id == user.id
    if not (is_passenger or is_driver):
        raise HTTPException(403, "Отзыв оставляет только участник поездки")
    if booking.status != "completed":
        raise HTTPException(400, "Отзыв возможен после завершения поездки")
    if session.exec(select(Review).where(Review.booking_id == booking.id)).first():
        raise HTTPException(409, "Отзыв по этой брони уже оставлен")

    target_id = trip.driver_id if is_passenger else booking.passenger_id
    review = Review(
        trip_id=trip.id,
        booking_id=booking.id,
        author_id=user.id,
        target_id=target_id,
        rating=data.rating,
        text=data.text,
    )
    session.add(review)
    session.commit()
    session.refresh(review)
    result = public(review)
    recalc_rating(session, target_id)
    session.commit()
    return result


@router.get("/trip/{trip_id}", response_model=List[ReviewRead])
def trip_reviews(trip_id: int, session: Session = Depends(get_session)):
    rows = session.exec(
        select(Review).where(Review.trip_id == trip_id).order_by(Review.id.desc())
    ).all()
    return [public(r) for r in rows]


@router.get("/user/{user_id}")
def user_rating(user_id: int, session: Session = Depends(get_session)):
    target = session.get(User, user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    rows = session.exec(
        select(Review).where(Review.target_id == user_id).order_by(Review.id.desc())
    ).all()
    return {
        "user_id": user_id,
        "full_name": target.full_name,
        "rating_avg": target.rating_avg,
        "rating_count": target.rating_count,
        "reviews": [
            {
                "id": r.id,
                "rating": r.rating,
                "text": r.text,
                "booking_id": r.booking_id,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }
