"""Попутъ — платформа совместных автомобильных поездок (FastAPI)."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import models  # noqa: F401  (регистрирует таблицы в metadata)
from database import init_db
from routers import admin, auth, bookings, pages, payments, reviews, trips, users
from seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed()
    yield


app = FastAPI(
    title="Попутъ",
    description=(
        "Платформа для поиска и организации совместных автомобильных поездок. "
        "Лабораторные работы №1–2, практические работы №10–12."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# статические файлы интерфейса
app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(trips.router)
app.include_router(bookings.router)
app.include_router(payments.router)
app.include_router(reviews.router)
app.include_router(admin.router)
app.include_router(pages.router)  # страницы интерфейса на Jinja2


@app.get("/api/health", tags=["Служебные"])
def health() -> dict:
    return {"service": "Попутъ", "docs": "/docs", "health": "ok"}
