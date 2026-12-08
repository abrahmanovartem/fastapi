"""К5. Отзывы и рейтинг участников."""
import os
from contextlib import asynccontextmanager
from typing import List

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Field as SField
from sqlmodel import Session, SQLModel, select

from common import current_user, engine, get_json, get_session, init_db, now, post_json

BOOKINGS_URL = os.getenv("BOOKINGS_URL", "http://127.0.0.1:8103")
TRIPS_URL = os.getenv("TRIPS_URL", "http://127.0.0.1:8102")
ACCOUNTS_URL = os.getenv("ACCOUNTS_URL", "http://127.0.0.1:8101")


class Review(SQLModel, table=True):
    __tablename__ = "reviews"

    id: int | None = SField(default=None, primary_key=True)
    trip_id: int = SField(index=True)
    booking_id: int = SField(index=True)
    author_id: int = SField(index=True)
    target_id: int = SField(index=True)
    rating: int = 5
    text: str = ""
    created_at: str = ""


class ReviewIn(BaseModel):
    booking_id: int
    rating: int = Field(ge=1, le=5)
    text: str = Field(default="", max_length=500)


router = APIRouter()


def as_public(r: Review) -> dict:
    return {
        "id": r.id,
        "trip_id": r.trip_id,
        "booking_id": r.booking_id,
        "author_id": r.author_id,
        "target_id": r.target_id,
        "rating": r.rating,
        "text": r.text,
        "created_at": r.created_at,
    }


async def recalc_rating(session: Session, user_id: int) -> None:
    rows = session.exec(select(Review).where(Review.target_id == user_id)).all()
    if not rows:
        await post_json(f"{ACCOUNTS_URL}/internal/users/{user_id}/rating", json={"rating_count": 0, "rating_avg": 0.0})
        return
    avg = round(sum(r.rating for r in rows) / len(rows), 2)
    await post_json(
        f"{ACCOUNTS_URL}/internal/users/{user_id}/rating",
        json={"rating_count": len(rows), "rating_avg": avg},
    )


@router.post("/api/reviews/", status_code=201)
async def create_review(data: ReviewIn, session: Session = Depends(get_session), user: dict = Depends(current_user)):
    booking = await get_json(f"{BOOKINGS_URL}/internal/bookings/{data.booking_id}")
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    trip = await get_json(f"{TRIPS_URL}/internal/trips/{booking['trip_id']}")
    if not trip:
        raise HTTPException(404, "Поездка не найдена")
    is_passenger = booking["passenger_id"] == user["id"]
    is_driver = trip["driver_id"] == user["id"]
    if not (is_passenger or is_driver):
        raise HTTPException(403, "Отзыв оставляет только участник поездки")
    if booking["status"] != "completed":
        raise HTTPException(400, "Отзыв возможен после завершения поездки")
    if session.exec(select(Review).where(Review.booking_id == booking["id"])).first():
        raise HTTPException(409, "Отзыв по этой брони уже оставлен")

    target_id = trip["driver_id"] if is_passenger else booking["passenger_id"]
    review = Review(
        trip_id=trip["id"],
        booking_id=booking["id"],
        author_id=user["id"],
        target_id=target_id,
        rating=data.rating,
        text=data.text,
        created_at=now().isoformat(),
    )
    session.add(review)
    session.commit()
    session.refresh(review)
    result = as_public(review)
    await recalc_rating(session, target_id)
    return result


@router.get("/api/reviews/booking/{booking_id}")
def booking_review(booking_id: int, session: Session = Depends(get_session)):
    """Отзыв по конкретной брони: 404, если его ещё нет."""
    review = session.exec(select(Review).where(Review.booking_id == booking_id)).first()
    if not review:
        raise HTTPException(404, "Отзыв по этой брони не оставлен")
    return as_public(review)


@router.get("/api/reviews/trip/{trip_id}", response_model=List[dict])
def trip_reviews(trip_id: int, session: Session = Depends(get_session)):
    rows = session.exec(select(Review).where(Review.trip_id == trip_id)).all()
    return [as_public(r) for r in rows]


@router.get("/api/reviews/user/{user_id}")
async def user_rating(user_id: int, session: Session = Depends(get_session)):
    rows = session.exec(select(Review).where(Review.target_id == user_id)).all()
    profile = None
    try:
        profile = await get_json(f"{ACCOUNTS_URL}/internal/users/{user_id}")
    except Exception:
        profile = None
    count = len(rows)
    avg = round(sum(r.rating for r in rows) / count, 2) if count else 0.0
    return {
        "user_id": user_id,
        "full_name": (profile or {}).get("full_name", ""),
        "rating_avg": (profile or {}).get("rating_avg", avg),
        "rating_count": count,
        "reviews": [as_public(r) for r in rows],
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Попутъ. К5. Отзывы и рейтинг", lifespan=lifespan)
app.include_router(router)
