"""Дополнительные тесты: профиль, маршрут, поездки, платежи, отзывы."""
from datetime import datetime, timedelta, timezone

from conftest import auth_headers, login_token

PASSENGER = ("passenger@poput.ru", "pass123")
DRIVER = ("driver@poput.ru", "driver123")
DRIVER2 = ("driver2@poput.ru", "driver123")


def test_logout(client):
    token = login_token(client, *PASSENGER)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_profile_update(client):
    headers = auth_headers(client, *PASSENGER)
    me = client.get("/api/auth/me", headers=headers).json()
    response = client.patch(
        f"/api/users/{me['id']}", json={"phone": "+7 900 777-88-99"}, headers=headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["phone"] == "+7 900 777-88-99"


def test_profile_update_foreign_user_forbidden(client):
    headers = auth_headers(client, *PASSENGER)
    response = client.patch("/api/users/1", json={"phone": "+7 000"}, headers=headers)
    assert response.status_code == 403


def test_route_calculation(client):
    response = client.post("/api/trips/route", json={"from_city": "Уфа", "to_city": "Казань"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["distance_km"] > 0
    assert data["waypoints"]


def test_route_unknown_city(client):
    response = client.post("/api/trips/route", json={"from_city": "Уфа", "to_city": "Готэм"})
    assert response.status_code == 404 or response.json().get("distance_km", 0) == 0


def test_driver_trip_lifecycle(client):
    headers = auth_headers(client, *DRIVER)
    departure = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    created = client.post("/api/trips/", json={
        "from_city": "Уфа",
        "to_city": "Туймазы",
        "departure_at": departure,
        "seats_total": 4,
        "price": 450,
        "distance_km": 190,
        "waypoints": "Алкино",
    }, headers=headers)
    assert created.status_code == 201, created.text
    trip_id = created.json()["id"]

    my = client.get("/api/trips/my", headers=headers)
    assert any(t["id"] == trip_id for t in my.json())

    card = client.get(f"/api/trips/{trip_id}")
    assert card.status_code == 200
    assert card.json()["to_city"] == "Туймазы"

    cancelled = client.post(f"/api/trips/{trip_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    missing = client.get(f"/api/trips/{trip_id}")
    assert missing.status_code == 404


def test_driver_without_documents_cannot_publish(client):
    payload = {
        "email": "driver.nodocs@poput.ru",
        "password": "secret123",
        "full_name": "Без Документов",
        "role": "driver",
    }
    client.post("/api/auth/register", json=payload)
    headers = auth_headers(client, payload["email"], payload["password"])
    departure = (datetime.now(timezone.utc) + timedelta(days=4)).isoformat()
    response = client.post("/api/trips/", json={
        "from_city": "Уфа", "to_city": "Салават",
        "departure_at": departure, "seats_total": 3, "price": 500,
    }, headers=headers)
    assert response.status_code == 403


def test_payments_my_list(client):
    passenger = auth_headers(client, *PASSENGER)
    response = client.get("/api/payments/my", headers=passenger)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_reviews_by_trip(client):
    response = client.get("/api/reviews/trip/1")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_review_user_profile(client):
    response = client.get("/api/reviews/user/2")
    assert response.status_code == 200
    data = response.json()
    assert "rating_avg" in data or "rating" in data


def test_my_documents(client):
    headers = auth_headers(client, *DRIVER)
    me = client.get("/api/auth/me", headers=headers).json()
    response = client.get(f"/api/users/{me['id']}/documents", headers=headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_my_bookings_list(client):
    headers = auth_headers(client, *PASSENGER)
    response = client.get("/api/bookings/my", headers=headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_booking_cancel_releases_seats(client):
    passenger = auth_headers(client, *PASSENGER)
    driver = auth_headers(client, *DRIVER2)
    trip = [t for t in client.get("/api/trips/").json() if t["to_city"] == "Казань"][0]
    before = trip["seats_free"]
    booking = client.post("/api/bookings/", json={"trip_id": trip["id"], "seats": 1}, headers=passenger)
    assert booking.status_code == 201, booking.text
    booking_id = booking.json()["id"]
    after_booking = client.get(f"/api/trips/{trip['id']}").json()["seats_free"]
    assert after_booking == before - 1

    cancelled = client.patch(f"/api/bookings/{booking_id}/cancel", headers=passenger)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    after_cancel = client.get(f"/api/trips/{trip['id']}").json()["seats_free"]
    assert after_cancel == before
