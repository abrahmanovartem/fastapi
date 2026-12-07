"""К2. Поездки: публикация, поиск, карточка и отмена."""
from datetime import date, datetime, time, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session
from deps import current_user
from models import DriverDocument, Trip, User
from schemas import RouteIn, RouteOut, TripIn, TripRead, TripUpdate

router = APIRouter(prefix="/api/trips", tags=["К2. Поездки"])

# Учебный «картографический сервис»: расстояния между городами по дорогам.
DISTANCES = {
    ("Уфа", "Стерлитамак"): 130,
    ("Уфа", "Октябрьский"): 180,
    ("Уфа", "Казань"): 420,
    ("Уфа", "Самара"): 470,
    ("Уфа", "Челябинск"): 400,
    ("Казань", "Москва"): 800,
    ("Стерлитамак", "Оренбург"): 260,
}
WAYPOINTS = {
    ("Уфа", "Казань"): "Октябрьский, Бавлы",
    ("Уфа", "Стерлитамак"): "Толбазы",
    ("Уфа", "Самара"): "Белебей, Октябрьский",
    ("Уфа", "Челябинск"): "Аша",
}


def public(session: Session, trip: Trip) -> TripRead:
    """Ответ по поездке вместе с данными водителя и автомобиля."""
    driver = session.get(User, trip.driver_id)
    doc = session.exec(
        select(DriverDocument).where(
            DriverDocument.user_id == trip.driver_id,
            DriverDocument.status == "approved",
        )
    ).first()
    data = trip.model_dump()
    data["driver_name"] = driver.full_name if driver else ""
    data["driver_rating"] = driver.rating_avg if driver else 0.0
    data["car"] = f"{doc.car_model} · {doc.car_plate}" if doc else ""
    return TripRead(**data)


def has_approved_docs(session: Session, user_id: int) -> bool:
    doc = session.exec(
        select(DriverDocument).where(
            DriverDocument.user_id == user_id,
            DriverDocument.status == "approved",
        )
    ).first()
    return doc is not None


@router.post("/route", response_model=RouteOut)
def calc_route(data: RouteIn):
    """Расчёт маршрута: расстояние, время в пути и ключевые пункты."""
    key = (data.from_city.strip(), data.to_city.strip())
    distance = DISTANCES.get(key) or DISTANCES.get((key[1], key[0]))
    if not distance:
        raise HTTPException(404, "Расстояние для этих городов не найдено")
    return RouteOut(
        from_city=key[0],
        to_city=key[1],
        distance_km=distance,
        duration_min=round(distance / 70 * 60),
        waypoints=WAYPOINTS.get(key, ""),
    )


@router.post("/", response_model=TripRead, status_code=status.HTTP_201_CREATED)
def create_trip(
    data: TripIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if user.role != "driver":
        raise HTTPException(403, "Поездки публикует только водитель")
    if not has_approved_docs(session, user.id):
        raise HTTPException(403, "Документы водителя не подтверждены")

    departure = data.departure_at
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)
    if departure <= datetime.now(timezone.utc):
        raise HTTPException(400, "Дата поездки должна быть в будущем")

    payload = data.model_dump()
    payload["departure_at"] = departure
    seats = payload.pop("seats_total")
    trip = Trip(
        driver_id=user.id,
        seats_total=seats,
        seats_free=seats,
        **payload,
    )
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return public(session, trip)


@router.get("/", response_model=List[TripRead])
def search_trips(
    from_city: Optional[str] = None,
    to_city: Optional[str] = None,
    date_from: Optional[date] = None,
    max_price: Optional[int] = None,
    seats: int = 1,
    sort: str = "departure",
    session: Session = Depends(get_session),
):
    query = select(Trip).where(
        Trip.status.in_(["published", "delayed"]),
        Trip.seats_free >= seats,
    )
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
    return [public(session, t) for t in trips]


@router.get("/my", response_model=List[TripRead])
def my_trips(
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if user.role != "driver":
        raise HTTPException(403, "Раздел доступен только водителю")
    trips = session.exec(
        select(Trip).where(Trip.driver_id == user.id).order_by(Trip.departure_at)
    ).all()
    return [public(session, t) for t in trips]


@router.get("/{trip_id}", response_model=TripRead)
def get_trip(trip_id: int, session: Session = Depends(get_session)):
    trip = session.get(Trip, trip_id)
    if not trip or trip.status == "cancelled":
        raise HTTPException(404, "Поездка не найдена")
    return public(session, trip)


@router.post("/{trip_id}/cancel", response_model=TripRead)
def cancel_trip(
    trip_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    trip = session.get(Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Поездка не найдена")
    if trip.driver_id != user.id and user.role != "admin":
        raise HTTPException(403, "Отменить поездку может только водитель")
    if trip.status == "completed":
        raise HTTPException(400, "Завершённую поездку отменить нельзя")
    trip.status = "cancelled"
    trip.seats_free = 0
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return public(session, trip)
