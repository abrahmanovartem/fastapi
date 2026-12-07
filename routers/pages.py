"""Маршруты страниц интерфейса (Jinja2). В схему OpenAPI не входят."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from database import get_session
from deps import optional_user
from models import Booking, DriverDocument, Review, Trip, User

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory="templates")

ROLES = {"passenger": "Пассажир", "driver": "Водитель", "admin": "Администратор"}
STATUSES = {
    "published": "Опубликована", "delayed": "Задержана", "cancelled": "Отменена",
    "completed": "Завершена", "pending": "Ожидает", "confirmed": "Подтверждена",
    "paid": "Оплачена", "approved": "Подтверждены", "rejected": "Отклонены",
    "active": "Активен", "blocked": "Заблокирован", "success": "Успешно", "failed": "Отказ",
}


def role_title(code: str) -> str:
    return ROLES.get(code, code)


def status_title(code: str) -> str:
    return STATUSES.get(code, code)


def booking_badge(code: str) -> str:
    if code in ("published", "paid", "approved", "active", "success", "confirmed"):
        return "b-ok"
    if code in ("pending", "delayed"):
        return "b-warn"
    if code in ("cancelled", "rejected", "blocked", "failed"):
        return "b-err"
    return "b-info"


def fmt_dt(value) -> str:
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    return str(value)


templates.env.filters["dt"] = fmt_dt
templates.env.globals["role_title"] = role_title
templates.env.globals["status_title"] = status_title
templates.env.globals["booking_badge"] = booking_badge


def render(request: Request, template: str, user: Optional[User], active: str, **ctx):
    return templates.TemplateResponse(
        request, template, {"user": user, "active": active, **ctx}
    )


def driver_car(session: Session, driver_id: int) -> str:
    doc = session.exec(
        select(DriverDocument).where(
            DriverDocument.user_id == driver_id,
            DriverDocument.status == "approved",
        )
    ).first()
    return f"{doc.car_model} · {doc.car_plate}" if doc else ""


@router.get("/login")
def login_page(request: Request, user: Optional[User] = Depends(optional_user)):
    if user:
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html", user, "login")


@router.get("/")
def search_page(
    request: Request,
    from_city: str = "",
    to_city: str = "",
    date_from: str = "",
    seats: int = 1,
    user: Optional[User] = Depends(optional_user),
    session: Session = Depends(get_session),
):
    query = select(Trip).where(
        Trip.status.in_(["published", "delayed"]),
        Trip.seats_free >= max(1, seats),
    )
    if from_city:
        query = query.where(Trip.from_city.ilike(f"%{from_city}%"))
    if to_city:
        query = query.where(Trip.to_city.ilike(f"%{to_city}%"))
    if date_from:
        try:
            day = datetime.strptime(date_from, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            query = query.where(Trip.departure_at >= day)
        except ValueError:
            date_from = ""

    trips = session.exec(query).all()
    trips.sort(key=lambda t: t.departure_at)
    items = []
    for trip in trips:
        driver = session.get(User, trip.driver_id)
        items.append({"trip": trip, "driver": driver, "car": driver_car(session, trip.driver_id)})
    return render(
        request, "search.html", user, "search",
        trips=items,
        filters={
            "from_city": from_city, "to_city": to_city,
            "date_from": date_from, "seats": seats,
        },
    )


@router.get("/trip/{trip_id}")
def trip_page(
    request: Request,
    trip_id: int,
    user: Optional[User] = Depends(optional_user),
    session: Session = Depends(get_session),
):
    trip = session.get(Trip, trip_id)
    if not trip or trip.status == "cancelled":
        return RedirectResponse("/", status_code=303)
    driver = session.get(User, trip.driver_id)
    reviews = session.exec(
        select(Review).where(Review.target_id == trip.driver_id).order_by(Review.id.desc())
    ).all()
    return render(
        request, "trip.html", user, "search",
        trip=trip, driver=driver,
        car=driver_car(session, trip.driver_id),
        reviews=reviews,
    )


@router.get("/bookings")
def bookings_page(
    request: Request,
    user: Optional[User] = Depends(optional_user),
    session: Session = Depends(get_session),
):
    if not user:
        return RedirectResponse("/login", status_code=303)
    rows = session.exec(
        select(Booking).where(Booking.passenger_id == user.id).order_by(Booking.id.desc())
    ).all()
    items = []
    for booking in rows:
        trip = session.get(Trip, booking.trip_id)
        driver = session.get(User, trip.driver_id) if trip else None
        items.append({"booking": booking, "trip": trip, "driver": driver})
    return render(request, "bookings.html", user, "bookings", bookings=items)


@router.get("/driver")
def driver_page(
    request: Request,
    user: Optional[User] = Depends(optional_user),
    session: Session = Depends(get_session),
):
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user.role != "driver":
        return RedirectResponse("/", status_code=303)
    trips = session.exec(
        select(Trip).where(Trip.driver_id == user.id).order_by(Trip.id.desc())
    ).all()
    docs = session.exec(
        select(DriverDocument).where(DriverDocument.user_id == user.id).order_by(DriverDocument.id.desc())
    ).all()
    return render(request, "driver.html", user, "driver", trips=trips, docs=docs)


@router.get("/admin")
def admin_page(
    request: Request,
    user: Optional[User] = Depends(optional_user),
    session: Session = Depends(get_session),
):
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user.role != "admin":
        return RedirectResponse("/", status_code=303)
    users = session.exec(select(User).order_by(User.id)).all()
    docs = session.exec(select(DriverDocument).order_by(DriverDocument.id.desc())).all()
    doc_items = [{"doc": d, "user": session.get(User, d.user_id)} for d in docs]
    trips = session.exec(select(Trip).order_by(Trip.departure_at.desc())).all()
    return render(
        request, "admin.html", user, "admin",
        users=users, docs=doc_items, trips=trips,
    )
