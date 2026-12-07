"""Демонстрационные данные для запуска приложения."""
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from database import engine
from models import Booking, DriverDocument, Trip, User
from security import hash_password


def seed() -> None:
    with Session(engine) as session:
        if session.exec(select(User)).first():
            return

        def make(email, password, name, role, phone="", rating=0.0, count=0):
            user = User(
                email=email,
                password_hash=hash_password(password),
                full_name=name,
                phone=phone,
                role=role,
                rating_avg=rating,
                rating_count=count,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            return user

        admin = make("admin@poput.ru", "admin123", "Администратор", "admin")
        driver1 = make("driver@poput.ru", "driver123", "Иванов Пётр", "driver",
                       "+7 900 111-22-33", 4.8, 5)
        driver2 = make("driver2@poput.ru", "driver123", "Сидоров Алексей", "driver",
                       "+7 900 222-33-44", 4.6, 3)
        passenger = make("passenger@poput.ru", "pass123", "Абрахманов Артём", "passenger",
                         "+7 900 333-44-55", 5.0, 2)
        make("passenger2@poput.ru", "pass123", "Петрова Мария", "passenger",
             "+7 900 444-55-66", 4.9, 4)

        for user in (driver1, driver2):
            session.add(DriverDocument(
                user_id=user.id,
                passport="1234 567890",
                license_no=f"02 АА {100000 + user.id}",
                car_model="Hyundai Solaris",
                car_plate=f"А{user.id}23ВС02",
                status="approved",
                comment="Документы проверены",
            ))
        session.commit()

        base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

        def trip(driver, frm, to, hours, seats, price, distance, waypoints, addr_from="", addr_to=""):
            t = Trip(
                driver_id=driver.id,
                from_city=frm,
                from_addr=addr_from or f"{frm}, автовокзал",
                to_city=to,
                to_addr=addr_to or f"{to}, центр",
                departure_at=base + timedelta(hours=hours),
                seats_total=seats,
                seats_free=seats,
                price=price,
                distance_km=distance,
                waypoints=waypoints,
            )
            session.add(t)
            session.commit()
            session.refresh(t)
            return t

        t1 = trip(driver1, "Уфа", "Стерлитамак", 20, 3, 300, 130, "Толбазы")
        t2 = trip(driver2, "Уфа", "Казань", 30, 3, 1000, 420, "Октябрьский, Бавлы")
        trip(driver1, "Уфа", "Октябрьский", 12, 2, 250, 180, "")

        booking = Booking(
            trip_id=t1.id,
            passenger_id=passenger.id,
            seats=1,
            total=t1.price,
            status="confirmed",
        )
        t1.seats_free -= 1
        session.add(t1)
        session.add(booking)
        session.commit()

