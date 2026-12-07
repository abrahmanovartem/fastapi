"""К2. Поездки: маршрут, публикация, поиск, карточка, отмена."""
import os
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Field as SField
from sqlmodel import Session, SQLModel, select

from common import current_user, engine, get_json, get_session, init_db, now, post_json

ACCOUNTS_URL = os.getenv("ACCOUNTS_URL", "http://127.0.0.1:8101")

ROUTES = {
    ("Уфа", "Октябрьский"): (180, 180, "Толбазы"),
    ("Уфа", "Стерлитамак"): (130, 120, "Толбазы"),
    ("Уфа", "Казань"): (420, 360, "Октябрьский, Бавлы"),
    ("Уфа", "Туймазы"): (190, 170, "Алкино"),
    ("Уфа", "Салават"): (200, 180, "Алкино"),
}


class Trip(SQLModel, table=True):
    __tablename__ = "trips"

    id: Optional[int] = SField(default=None, primary_key=True)
    driver_id: int = SField(index=True)
    from_city: str = SField(index=True, max_length=80)
    from_addr: str = ""
    to_city: str = SField(index=True, max_length=80)
    to_addr: str = ""
    departure_at: datetime = SField(default_factory=now)
    seats_total: int = 3
    seats_free: int = 3
    price: int = 0
    distance_km: int = 0
    waypoints: str = ""
    status: str = "published"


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


class RouteIn(BaseModel):
    from_city: str
    to_city: str


class SeatsIn(BaseModel):
    delta: int


router = APIRouter()


def as_public(trip: Trip, driver: Optional[dict] = None) -> dict:
    return {
        "id": trip.id,
        "driver_id": trip.driver_id,
        "driver_name": (driver or {}).get("full_name", ""),
        "driver_rating": (driver or {}).get("rating_avg", 0.0),
        "driver_rating_count": (driver or {}).get("rating_count", 0),
        "car": "",
        "from_city": trip.from_city,
        "from_addr": trip.from_addr,
        "to_city": trip.to_city,
        "to_addr": trip.to_addr,
        "departure_at": trip.departure_at.isoformat(),
        "seats_total": trip.seats_total,
        "seats_free": trip.seats_free,
        "price": trip.price,
        "distance_km": trip.distance_km,
        "waypoints": trip.waypoints,
        "status": trip.status,
    }


async def driver_info(session: Session, trip: Trip) -> dict:
    try:
        driver = await get_json(f"{ACCOUNTS_URL}/internal/users/{trip.driver_id}")
    except Exception:
        driver = None
    if driver:
        docs = await get_json(f"{ACCOUNTS_URL}/internal/users/{trip.driver_id}/documents")
        approved = [d for d in docs if d["status"] == "approved"]
        if approved:
            driver["car"] = f"{approved[0]['car_model']} · {approved[0]['car_plate']}"
    return driver or {}


@router.post("/api/trips/route")
def calc_route(data: RouteIn):
    key = (data.from_city.strip().title(), data.to_city.strip().title())
    if key not in ROUTES:
        distance, minutes, points = 250, 210, ""
    else:
        distance, minutes, points = ROUTES[key]
    return {
        "from_city": key[0],
        "to_city": key[1],
        "distance_km": distance,
        "duration_min": minutes,
        "waypoints": points,
    }


@router.post("/api/trips/", status_code=201)
async def create_trip(data: TripIn, session: Session = Depends(get_session), user: dict = Depends(current_user)):
    if user["role"] != "driver":
        raise HTTPException(403, "Поездки публикует только водитель")
    docs = await get_json(f"{ACCOUNTS_URL}/internal/users/{user['id']}/documents")
    if not any(d["status"] == "approved" for d in docs):
        raise HTTPException(403, "Документы водителя не подтверждены")
    departure = data.departure_at
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    if departure <= now():
        raise HTTPException(400, "Дата выезда должна быть в будущем")
    trip = Trip(
        driver_id=user["id"],
        from_city=data.from_city,
        from_addr=data.from_addr or f"{data.from_city}, автовокзал",
        to_city=data.to_city,
        to_addr=data.to_addr or f"{data.to_city}, центр",
        departure_at=departure,
        seats_total=data.seats_total,
        seats_free=data.seats_total,
        price=data.price,
        distance_km=data.distance_km,
        waypoints=data.waypoints,
    )
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return as_public(trip, await driver_info(session, trip))


@router.get("/api/trips/", response_model=List[dict])
async def search_trips(
    from_city: Optional[str] = None,
    to_city: Optional[str] = None,
    date_from: Optional[date] = None,
    max_price: Optional[int] = None,
    seats: int = 1,
    sort: str = "departure",
    session: Session = Depends(get_session),
):
    query = select(Trip).where(Trip.status == "published", Trip.seats_free >= seats)
    if from_city:
        query = query.where(Trip.from_city.ilike(f"%{from_city}%"))
    if to_city:
        query = query.where(Trip.to_city.ilike(f"%{to_city}%"))
    if date_from:
        query = query.where(
            Trip.departure_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if max_price:
        query = query.where(Trip.price <= max_price)
    trips = session.exec(query).all()
    if sort == "price":
        trips.sort(key=lambda t: t.price)
    elif sort == "seats":
        trips.sort(key=lambda t: -t.seats_free)
    else:
        trips.sort(key=lambda t: t.departure_at)
    result = []
    for trip in trips:
        item = as_public(trip, await driver_info(session, trip))
        result.append(item)
    return result


@router.get("/api/trips/my", response_model=List[dict])
async def my_trips(session: Session = Depends(get_session), user: dict = Depends(current_user)):
    trips = session.exec(
        select(Trip).where(Trip.driver_id == user["id"]).order_by(Trip.id.desc())
    ).all()
    return [as_public(t, await driver_info(session, t)) for t in trips]


@router.get("/api/trips/{trip_id}")
async def get_trip(trip_id: int, session: Session = Depends(get_session)):
    trip = session.get(Trip, trip_id)
    if not trip or trip.status == "cancelled":
        raise HTTPException(404, "Поездка не найдена")
    return as_public(trip, await driver_info(session, trip))


@router.post("/api/trips/{trip_id}/cancel")
async def cancel_trip(trip_id: int, session: Session = Depends(get_session), user: dict = Depends(current_user)):
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Поездка не найдена")
    if trip.driver_id != user["id"]:
        raise HTTPException(403, "Отменить может только водитель поездки")
    trip.status = "cancelled"
    trip.seats_free = 0
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return as_public(trip)


# ---------------- внутренние операции ----------------
@router.get("/internal/trips/{trip_id}")
def internal_trip(trip_id: int, session: Session = Depends(get_session)):
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Поездка не найдена")
    driver = None
    return as_public(trip, driver)


@router.post("/internal/trips/{trip_id}/seats")
def change_seats(trip_id: int, data: SeatsIn, session: Session = Depends(get_session)):
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Поездка не найдена")
    free = trip.seats_free - data.delta
    if free < 0 or free > trip.seats_total:
        raise HTTPException(409, "Недостаточно свободных мест")
    trip.seats_free = free
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return as_public(trip, None)


def seed() -> None:
    with Session(engine) as session:
        if session.exec(select(Trip)).first():
            return
        base = now().replace(minute=0, second=0, microsecond=0)
        data = [
            (2, "Уфа", "Стерлитамак", 20, 3, 300, 130, "Толбазы"),
            (3, "Уфа", "Казань", 30, 3, 1000, 420, "Октябрьский, Бавлы"),
            (2, "Уфа", "Октябрьский", 12, 2, 250, 180, ""),
        ]
        for driver_id, frm, to, hours, seats, price, distance, points in data:
            trip = Trip(
                driver_id=driver_id,
                from_city=frm,
                from_addr=f"{frm}, автовокзал",
                to_city=to,
                to_addr=f"{to}, центр",
                departure_at=base + timedelta(hours=hours),
                seats_total=seats,
                seats_free=seats,
                price=price,
                distance_km=distance,
                waypoints=points,
            )
            session.add(trip)
            session.commit()
        first = session.exec(select(Trip).where(Trip.id == 1)).first()
        if first:
            first.seats_free = 2
            session.add(first)
            session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed()
    yield


app = FastAPI(title="Попутъ. К2. Поездки", lifespan=lifespan)
app.include_router(router)



