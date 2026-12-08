"""Тесты микросервисов платформы «Попутъ»."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from conftest import ACCOUNTS, ADMIN, BOOKINGS, PAYMENTS, REVIEWS, TRIPS, UI, headers, login

PASSENGER = ("passenger@poput.ru", "pass123")
DRIVER = ("driver@poput.ru", "driver123")
DRIVER2 = ("driver2@poput.ru", "driver123")
ADMIN_USER = ("admin@poput.ru", "admin123")


# ---------------- К1. Учётные записи ----------------
def test_ui_health(client, services):
    response = client.get(f"{UI}/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Попутъ"
    assert len(body["services"]) == 7


def test_login_ok(client, services):
    data = login(client, ACCOUNTS, *PASSENGER)
    assert data["user"]["role"] == "passenger"
    assert data["access_token"]


def test_login_wrong_password(client, services):
    response = client.post(f"{ACCOUNTS}/api/auth/login",
                           json={"email": PASSENGER[0], "password": "wrong"})
    assert response.status_code == 401


def test_login_blocked_user(client, services):
    admin = headers(*ADMIN_USER)
    users = client.get(f"{ADMIN}/api/admin/users", headers=admin).json()
    victim = [u for u in users if u["email"] == "passenger2@poput.ru"][0]
    client.patch(f"{ADMIN}/api/admin/users/{victim['id']}/status",
                 json={"status": "blocked"}, headers=admin)
    try:
        response = client.post(f"{ACCOUNTS}/api/auth/login",
                               json={"email": "passenger2@poput.ru", "password": "pass123"})
        assert response.status_code == 403
    finally:
        client.patch(f"{ADMIN}/api/admin/users/{victim['id']}/status",
                     json={"status": "active"}, headers=admin)


def test_register_and_me(client, services):
    payload = {"email": "new.user@poput.ru", "password": "secret123",
               "full_name": "Новый Пользователь", "role": "passenger"}
    created = client.post(f"{ACCOUNTS}/api/auth/register", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["email"] == payload["email"]
    token = client.post(f"{ACCOUNTS}/api/auth/login",
                        json={"email": payload["email"], "password": payload["password"]})
    auth = {"Authorization": f"Bearer {token.json()['access_token']}"}
    me = client.get(f"{ACCOUNTS}/api/auth/me", headers=auth)
    assert me.status_code == 200 and me.json()["email"] == payload["email"]


def test_register_duplicate_email(client, services):
    response = client.post(f"{ACCOUNTS}/api/auth/register",
                           json={"email": PASSENGER[0], "password": "secret123",
                                 "full_name": "Дубль", "role": "passenger"})
    assert response.status_code == 409


def test_logout_revokes_token(client, services):
    data = login(client, ACCOUNTS, *PASSENGER)
    auth = {"Authorization": f"Bearer {data['access_token']}"}
    assert client.get(f"{ACCOUNTS}/api/auth/me", headers=auth).status_code == 200
    assert client.post(f"{ACCOUNTS}/api/auth/logout", headers=auth).status_code == 200
    assert client.get(f"{ACCOUNTS}/api/auth/me", headers=auth).status_code == 401


def test_profile_update_and_foreign_forbidden(client, services):
    auth = headers(*PASSENGER)
    me = client.get(f"{ACCOUNTS}/api/auth/me", headers=auth).json()
    updated = client.patch(f"{ACCOUNTS}/api/users/{me['id']}",
                           json={"phone": "+7 900 777-88-99"}, headers=auth)
    assert updated.status_code == 200 and updated.json()["phone"].endswith("88-99")
    assert client.patch(f"{ACCOUNTS}/api/users/1", json={"phone": "+7 000"},
                        headers=auth).status_code == 403


def test_my_documents(client, services):
    auth = headers(*DRIVER)
    me = client.get(f"{ACCOUNTS}/api/auth/me", headers=auth).json()
    response = client.get(f"{ACCOUNTS}/api/users/{me['id']}/documents", headers=auth)
    assert response.status_code == 200 and isinstance(response.json(), list)


# ---------------- К2. Поездки ----------------
def test_trips_search_and_filters(client, services):
    trips = client.get(f"{TRIPS}/api/trips/")
    assert trips.status_code == 200 and len(trips.json()) >= 3
    kazan = client.get(f"{TRIPS}/api/trips/", params={"to_city": "Казань"})
    assert len(kazan.json()) == 1
    cheap = client.get(f"{TRIPS}/api/trips/", params={"max_price": 300})
    assert all(t["price"] <= 300 for t in cheap.json())


def test_route_calculation(client, services):
    response = client.post(f"{TRIPS}/api/trips/route",
                           json={"from_city": "Уфа", "to_city": "Казань"})
    assert response.status_code == 200
    assert response.json()["distance_km"] > 0


def test_trip_publish_requires_documents(client, services):
    auth = headers("driver.nodocs@poput.ru", "secret123") if False else None
    payload = {"email": "driver.nodocs@poput.ru", "password": "secret123",
               "full_name": "Без Документов", "role": "driver"}
    client.post(f"{ACCOUNTS}/api/auth/register", json=payload)
    auth = headers(payload["email"], payload["password"])
    when = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    response = client.post(f"{TRIPS}/api/trips/", headers=auth, json={
        "from_city": "Уфа", "to_city": "Салават", "departure_at": when,
        "seats_total": 3, "price": 500,
    })
    assert response.status_code == 403


def test_driver_trip_lifecycle(client, services):
    auth = headers(*DRIVER)
    when = (datetime.now(timezone.utc) + timedelta(days=4)).isoformat()
    created = client.post(f"{TRIPS}/api/trips/", headers=auth, json={
        "from_city": "Уфа", "to_city": "Туймазы", "departure_at": when,
        "seats_total": 4, "price": 450, "distance_km": 190, "waypoints": "Алкино",
    })
    assert created.status_code == 201, created.text
    trip_id = created.json()["id"]
    assert any(t["id"] == trip_id for t in client.get(f"{TRIPS}/api/trips/my", headers=auth).json())
    assert client.get(f"{TRIPS}/api/trips/{trip_id}").json()["to_city"] == "Туймазы"
    cancelled = client.post(f"{TRIPS}/api/trips/{trip_id}/cancel", headers=auth)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert client.get(f"{TRIPS}/api/trips/{trip_id}").status_code == 404


# ---------------- К3. Бронирование ----------------
def test_booking_insufficient_seats(client, services):
    auth = headers(*PASSENGER)
    trips = client.get(f"{TRIPS}/api/trips/").json()
    trip = sorted(trips, key=lambda t: t["seats_free"])[0]
    response = client.post(f"{BOOKINGS}/api/bookings/", headers=auth,
                           json={"trip_id": trip["id"], "seats": trip["seats_free"] + 1})
    assert response.status_code == 409


def test_driver_cannot_book_own_trip(client, services):
    auth = headers(*DRIVER2)
    trips = client.get(f"{TRIPS}/api/trips/").json()
    own = [t for t in trips if t["driver_name"] == "Сидоров Алексей"][0]
    response = client.post(f"{BOOKINGS}/api/bookings/", headers=auth,
                           json={"trip_id": own["id"], "seats": 1})
    assert response.status_code == 403


def test_my_bookings_list(client, services):
    auth = headers(*PASSENGER)
    response = client.get(f"{BOOKINGS}/api/bookings/my", headers=auth)
    assert response.status_code == 200 and isinstance(response.json(), list)


def test_booking_cancel_releases_seats(client, services):
    passenger = headers(*PASSENGER)
    trips = client.get(f"{TRIPS}/api/trips/").json()
    trip = [t for t in trips if t["to_city"] == "Казань"][0]
    before = trip["seats_free"]
    booking = client.post(f"{BOOKINGS}/api/bookings/", headers=passenger,
                          json={"trip_id": trip["id"], "seats": 1})
    assert booking.status_code == 201, booking.text
    assert client.get(f"{TRIPS}/api/trips/{trip['id']}").json()["seats_free"] == before - 1
    cancelled = client.patch(f"{BOOKINGS}/api/bookings/{booking.json()['id']}/cancel",
                             headers=passenger)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert client.get(f"{TRIPS}/api/trips/{trip['id']}").json()["seats_free"] == before


def test_driver_trip_bookings_and_confirm(client, services):
    passenger = headers(*PASSENGER)
    driver = headers(*DRIVER2)
    trip = [t for t in client.get(f"{TRIPS}/api/trips/").json() if t["to_city"] == "Казань"][0]
    created = client.post(f"{BOOKINGS}/api/bookings/", headers=passenger,
                          json={"trip_id": trip["id"], "seats": 1})
    assert created.status_code == 201, created.text
    booking_id = created.json()["id"]

    incoming = client.get(f"{BOOKINGS}/api/bookings/trip/{trip['id']}", headers=driver)
    assert incoming.status_code == 200
    item = [b for b in incoming.json() if b["id"] == booking_id][0]
    assert item["passenger_name"]

    forbidden = client.get(f"{BOOKINGS}/api/bookings/trip/{trip['id']}", headers=passenger)
    assert forbidden.status_code == 403

    confirmed = client.patch(f"{BOOKINGS}/api/bookings/{booking_id}/status",
                             json={"status": "confirmed"}, headers=driver)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "confirmed"


# ---------------- К4. Оплата ----------------
def test_full_booking_payment_review_flow(client, services):
    passenger = headers(*PASSENGER)
    driver = headers(*DRIVER2)
    trip = [t for t in client.get(f"{TRIPS}/api/trips/").json() if t["to_city"] == "Казань"][0]

    booked = client.post(f"{BOOKINGS}/api/bookings/", headers=passenger,
                         json={"trip_id": trip["id"], "seats": 2})
    assert booked.status_code == 201, booked.text
    booking_id = booked.json()["id"]
    assert booked.json()["total"] == trip["price"] * 2

    confirmed = client.patch(f"{BOOKINGS}/api/bookings/{booking_id}/status",
                             json={"status": "confirmed"}, headers=driver)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "confirmed"

    payment = client.post(f"{PAYMENTS}/api/payments/", headers=passenger,
                          json={"booking_id": booking_id})
    assert payment.status_code == 201, payment.text
    gateway_id = payment.json()["gateway_id"]

    callback = client.post(f"{PAYMENTS}/api/payments/callback", json={
        "event_id": f"test-{gateway_id}", "gateway_id": gateway_id, "result": "success",
    })
    assert callback.status_code == 200 and callback.json()["booking_status"] == "paid"

    completed = client.patch(f"{BOOKINGS}/api/bookings/{booking_id}/status",
                             json={"status": "completed"}, headers=driver)
    assert completed.status_code == 200 and completed.json()["status"] == "completed"

    assert client.get(f"{REVIEWS}/api/reviews/booking/{booking_id}").status_code == 404
    review = client.post(f"{REVIEWS}/api/reviews/", headers=passenger, json={
        "booking_id": booking_id, "rating": 5, "text": "Доехали вовремя",
    })
    assert review.status_code == 201, review.text
    saved = client.get(f"{REVIEWS}/api/reviews/booking/{booking_id}")
    assert saved.status_code == 200 and saved.json()["rating"] == 5
    again = client.post(f"{REVIEWS}/api/reviews/", headers=passenger, json={
        "booking_id": booking_id, "rating": 4, "text": "Повтор",
    })
    assert again.status_code == 409


def test_callback_idempotent(client, services):
    passenger = headers(*PASSENGER)
    driver = headers(*DRIVER)
    trip = [t for t in client.get(f"{TRIPS}/api/trips/").json() if t["to_city"] == "Стерлитамак"][0]
    booking = client.post(f"{BOOKINGS}/api/bookings/", headers=passenger,
                          json={"trip_id": trip["id"], "seats": 1})
    booking_id = booking.json()["id"]
    client.patch(f"{BOOKINGS}/api/bookings/{booking_id}/status",
                 json={"status": "confirmed"}, headers=driver)
    payment = client.post(f"{PAYMENTS}/api/payments/", headers=passenger,
                          json={"booking_id": booking_id})
    gateway_id = payment.json()["gateway_id"]
    payload = {"event_id": f"idem-{gateway_id}", "gateway_id": gateway_id, "result": "success"}
    assert client.post(f"{PAYMENTS}/api/payments/callback", json=payload).status_code == 200
    second = client.post(f"{PAYMENTS}/api/payments/callback", json=payload)
    assert second.status_code == 200
    assert second.json()["message"] == "Событие уже обработано"


def test_payments_my_list(client, services):
    response = client.get(f"{PAYMENTS}/api/payments/my", headers=headers(*PASSENGER))
    assert response.status_code == 200 and isinstance(response.json(), list)


# ---------------- К5. Отзывы ----------------
def test_review_requires_completed_booking(client, services):
    passenger = headers(*PASSENGER)
    trip = [t for t in client.get(f"{TRIPS}/api/trips/").json() if t["to_city"] == "Октябрьский"][0]
    booking = client.post(f"{BOOKINGS}/api/bookings/", headers=passenger,
                          json={"trip_id": trip["id"], "seats": 1})
    response = client.post(f"{REVIEWS}/api/reviews/", headers=passenger, json={
        "booking_id": booking.json()["id"], "rating": 5, "text": "Рано",
    })
    assert response.status_code == 400


def test_reviews_by_trip(client, services):
    response = client.get(f"{REVIEWS}/api/reviews/trip/1")
    assert response.status_code == 200 and isinstance(response.json(), list)


def test_review_user_profile(client, services):
    response = client.get(f"{REVIEWS}/api/reviews/user/2")
    assert response.status_code == 200
    body = response.json()
    assert {"rating_avg", "rating_count", "reviews"} <= set(body)


# ---------------- К6. Администрирование ----------------
def test_admin_forbidden_for_passenger(client, services):
    response = client.get(f"{ADMIN}/api/admin/users", headers=headers(*PASSENGER))
    assert response.status_code == 403


def test_admin_block_and_unblock(client, services):
    admin = headers(*ADMIN_USER)
    users = client.get(f"{ADMIN}/api/admin/users", headers=admin).json()
    victim = [u for u in users if u["email"] == "passenger2@poput.ru"][0]
    try:
        blocked = client.patch(f"{ADMIN}/api/admin/users/{victim['id']}/status",
                               json={"status": "blocked"}, headers=admin)
        assert blocked.status_code == 200
        attempt = client.post(f"{ACCOUNTS}/api/auth/login",
                              json={"email": "passenger2@poput.ru", "password": "pass123"})
        assert attempt.status_code == 403
    finally:
        assert client.patch(f"{ADMIN}/api/admin/users/{victim['id']}/status",
                            json={"status": "active"}, headers=admin).status_code == 200


def test_admin_documents_verify(client, services):
    admin = headers(*ADMIN_USER)
    payload = {"email": "driver.newmicro@poput.ru", "password": "secret123",
               "full_name": "Новиков Иван", "role": "driver"}
    created = client.post(f"{ACCOUNTS}/api/auth/register", json=payload)
    assert created.status_code == 201
    driver_id = created.json()["id"]
    driver_auth = headers(payload["email"], payload["password"])
    submitted = client.post(f"{ACCOUNTS}/api/users/{driver_id}/documents", headers=driver_auth, json={
        "passport": "9876 543210", "license_no": "02 АА 999999",
        "car_model": "Kia Rio", "car_plate": "В777АА02",
    })
    assert submitted.status_code == 201, submitted.text
    doc_id = submitted.json()["id"]
    pending = client.get(f"{ADMIN}/api/admin/documents", headers=admin)
    assert any(d["id"] == doc_id for d in pending.json())
    verdict = client.patch(f"{ADMIN}/api/admin/documents/{doc_id}",
                           json={"status": "approved", "comment": "Проверено"}, headers=admin)
    assert verdict.status_code == 200 and verdict.json()["status"] == "approved"
    assert client.get(f"{ADMIN}/api/admin/actions", headers=admin).json()


# ---------------- Интерфейс ----------------
def test_ui_pages_and_proxy(client, services):
    page = client.get(f"{UI}/login")
    assert page.status_code == 200 and "Попутъ" in page.text

    login(client, UI, *PASSENGER)
    search = client.get(f"{UI}/")
    assert search.status_code == 200 and "Поиск поездки" in search.text

    proxy_trips = client.get(f"{UI}/api/trips/")
    assert proxy_trips.status_code == 200 and len(proxy_trips.json()) >= 1

    assert client.get(f"{UI}/bookings").status_code == 200




