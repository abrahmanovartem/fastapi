"""Интерфейс (BFF): страницы на Jinja2 и прокси к микросервисам."""
import os
from contextlib import asynccontextmanager
from datetime import datetime
from types import SimpleNamespace
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

ACCOUNTS_URL = os.getenv("ACCOUNTS_URL", "http://127.0.0.1:8101")
TRIPS_URL = os.getenv("TRIPS_URL", "http://127.0.0.1:8102")
BOOKINGS_URL = os.getenv("BOOKINGS_URL", "http://127.0.0.1:8103")
PAYMENTS_URL = os.getenv("PAYMENTS_URL", "http://127.0.0.1:8104")
REVIEWS_URL = os.getenv("REVIEWS_URL", "http://127.0.0.1:8105")
ADMIN_URL = os.getenv("ADMIN_URL", "http://127.0.0.1:8106")

ROUTING = {
    "auth": ACCOUNTS_URL,
    "users": ACCOUNTS_URL,
    "trips": TRIPS_URL,
    "bookings": BOOKINGS_URL,
    "payments": PAYMENTS_URL,
    "reviews": REVIEWS_URL,
    "admin": ADMIN_URL,
}

ROLES = {"passenger": "Пассажир", "driver": "Водитель", "admin": "Администратор"}
STATUSES = {
    "published": "Опубликована", "delayed": "Задержана", "cancelled": "Отменена",
    "completed": "Завершена", "pending": "Ожидает", "confirmed": "Подтверждена",
    "paid": "Оплачена", "approved": "Подтверждены", "rejected": "Отклонены",
    "active": "Активен", "blocked": "Заблокирован", "success": "Успешно", "failed": "Отказ",
}

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))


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
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    return str(value)


templates.env.filters["dt"] = fmt_dt
templates.env.globals.update(role_title=role_title, status_title=status_title, booking_badge=booking_badge)


def ns(value):
    """Преобразует словари в объекты, чтобы шаблоны работали через точку."""
    if isinstance(value, dict):
        return SimpleNamespace(**{k: ns(v) for k, v in value.items()})
    if isinstance(value, list):
        return [ns(item) for item in value]
    return value


async def call(url: str, request: Request, method: str = "GET", **kwargs):
    headers = {}
    if request.headers.get("authorization"):
        headers["Authorization"] = request.headers["authorization"]
    async with httpx.AsyncClient(timeout=6.0, trust_env=False) as client:
        response = await client.request(
            method, url, headers=headers, cookies=request.cookies, **kwargs
        )
    if response.status_code >= 400:
        return None
    return response.json()


async def current(request: Request):
    try:
        return await call(f"{ACCOUNTS_URL}/api/auth/me", request)
    except httpx.HTTPError:
        return None


def render(request: Request, template: str, user, active: str, **ctx):
    return templates.TemplateResponse(request, template, {"user": ns(user), "active": active, **ctx})


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="Попутъ. Интерфейс", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")


@app.get("/api/health")
def health() -> dict:
    return {"service": "Попутъ", "gateway": "ui", "services": sorted(ROUTING)}

@app.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "DELETE"])
async def proxy(path: str, request: Request):
    """Прокси запросов страниц к сервисам, чтобы браузер работал с одним адресом."""
    segment = path.split("/", 1)[0]
    base = ROUTING.get(segment)
    if not base:
        return Response(status_code=404, content='{"detail":"Неизвестный путь"}', media_type="application/json")
    headers = {}
    if request.headers.get("authorization"):
        headers["authorization"] = request.headers["authorization"]
    if request.headers.get("content-type"):
        headers["content-type"] = request.headers["content-type"]
    body = await request.body()
    async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
        response = await client.request(
            request.method,
            f"{base}/api/{path}",
            headers=headers,
            cookies=request.cookies,
            content=body or None,
        )
    out = Response(content=response.content, status_code=response.status_code)
    out.headers["content-type"] = response.headers.get("content-type", "application/json")
    for cookie in response.headers.get_list("set-cookie"):
        out.headers.append("set-cookie", cookie)
    return out


@app.get("/login")
async def login_page(request: Request):
    user = await current(request)
    if user:
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html", user, "login")


@app.get("/register")
async def register_page(request: Request):
    user = await current(request)
    if user:
        return RedirectResponse("/", status_code=303)
    return render(request, "register.html", user, "register")


@app.get("/profile")
async def profile_page(request: Request):
    user = await current(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    docs = await call(f"{ACCOUNTS_URL}/api/users/{user['id']}/documents", request) or []
    return render(request, "profile.html", user, "profile", profile=ns(user), docs=ns(docs))


@app.get("/")
async def search_page(
    request: Request,
    from_city: str = "",
    to_city: str = "",
    date_from: str = "",
    seats: int = 1,
):
    user = await current(request)
    params = {"seats": seats, "sort": "departure"}
    if from_city:
        params["from_city"] = from_city
    if to_city:
        params["to_city"] = to_city
    if date_from:
        params["date_from"] = date_from
    trips = await call(f"{TRIPS_URL}/api/trips/", request, params=params) or []
    items = [{"trip": ns(t), "driver": ns({"full_name": t["driver_name"], "rating_avg": t["driver_rating"], "rating_count": t.get("driver_rating_count", 0)}), "car": t.get("car", "")} for t in trips]
    return render(
        request, "search.html", user, "search", trips=items,
        filters={"from_city": from_city, "to_city": to_city, "date_from": date_from, "seats": seats},
    )


@app.get("/trip/{trip_id}")
async def trip_page(request: Request, trip_id: int):
    user = await current(request)
    trip = await call(f"{TRIPS_URL}/api/trips/{trip_id}", request)
    if not trip:
        return RedirectResponse("/", status_code=303)
    reviews = await call(f"{REVIEWS_URL}/api/reviews/user/{trip['driver_id']}", request) or {}
    driver = {
        "full_name": trip["driver_name"],
        "rating_avg": trip["driver_rating"],
        "rating_count": reviews.get("rating_count", 0),
    }
    return render(
        request, "trip.html", user, "search",
        trip=ns(trip), driver=ns(driver), car=trip.get("car", ""),
        reviews=ns(reviews.get("reviews", [])),
    )


@app.get("/bookings")
async def bookings_page(request: Request):
    user = await current(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    rows = await call(f"{BOOKINGS_URL}/api/bookings/my", request) or []
    items = []
    for booking in rows:
        trip = await call(f"{TRIPS_URL}/api/trips/{booking['trip_id']}", request)
        if not trip:
            trip = {"from_city": "—", "to_city": "—", "from_addr": "", "departure_at": ""}
        review = None
        if booking["status"] == "completed":
            review = await call(f"{REVIEWS_URL}/api/reviews/booking/{booking['id']}", request)
        items.append({
            "booking": ns(booking),
            "trip": ns(trip),
            "driver": ns({"full_name": trip["driver_name"]}),
            "review": ns(review) if review else None,
        })
    return render(request, "bookings.html", user, "bookings", bookings=items)


@app.get("/driver")
async def driver_page(request: Request):
    user = await current(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "driver":
        return RedirectResponse("/", status_code=303)
    trips = await call(f"{TRIPS_URL}/api/trips/my", request) or []
    docs = await call(f"{ACCOUNTS_URL}/api/users/{user['id']}/documents", request) or []
    incoming = []
    for trip in trips:
        rows = await call(f"{BOOKINGS_URL}/api/bookings/trip/{trip['id']}", request) or []
        for booking in rows:
            incoming.append({
                "booking": ns(booking),
                "trip": ns(trip),
                "passenger_name": booking.get("passenger_name", ""),
            })
    return render(
        request, "driver.html", user, "driver",
        trips=ns(trips), docs=ns(docs), incoming=incoming,
    )


@app.get("/admin")
async def admin_page(request: Request):
    user = await current(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "admin":
        return RedirectResponse("/", status_code=303)
    users = await call(f"{ADMIN_URL}/api/admin/users", request) or []
    docs = await call(f"{ADMIN_URL}/api/admin/documents", request) or []
    trips = await call(f"{TRIPS_URL}/api/trips/", request) or []
    doc_items = [{"doc": d, "user": {"full_name": ""}} for d in docs]
    return render(request, "admin.html", user, "admin", users=ns(users), docs=ns(doc_items), trips=ns(trips))





