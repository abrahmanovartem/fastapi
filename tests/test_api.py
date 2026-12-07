"""Тесты API платформы «Попутъ»."""
from conftest import auth_headers, login_token

PASSENGER = ("passenger@poput.ru", "pass123")
DRIVER = ("driver@poput.ru", "driver123")
DRIVER2 = ("driver2@poput.ru", "driver123")
ADMIN = ("admin@poput.ru", "admin123")


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "Попутъ"


def test_login_ok(client):
    response = client.post("/api/auth/login", json={"email": PASSENGER[0], "password": PASSENGER[1]})
    assert response.status_code == 200
    data = response.json()
    assert data["access_token"]
    assert data["user"]["role"] == "passenger"


def test_login_wrong_password(client):
    response = client.post("/api/auth/login", json={"email": PASSENGER[0], "password": "wrong"})
    assert response.status_code == 401


def test_register_and_me(client):
    payload = {
        "email": "new.user@poput.ru",
        "password": "secret123",
        "full_name": "Новый Пользователь",
        "phone": "+7 900 000-00-00",
        "role": "passenger",
    }
    created = client.post("/api/auth/register", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["email"] == payload["email"]
    token = login_token(client, payload["email"], payload["password"])
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == payload["email"]


def test_register_duplicate_email(client):
    payload = {
        "email": PASSENGER[0],
        "password": "secret123",
        "full_name": "Дубль",
        "role": "passenger",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 409


def test_unauthorized_booking_list(client):
    client.cookies.clear()
    response = client.get("/api/bookings/my")
    assert response.status_code == 401


def test_trips_search_and_filters(client):
    headers = auth_headers(client, *PASSENGER)
    all_trips = client.get("/api/trips/", headers=headers)
    assert all_trips.status_code == 200
    assert len(all_trips.json()) >= 3

    kazan = client.get("/api/trips/", params={"to_city": "Казань"}, headers=headers)
    assert kazan.status_code == 200
    assert all("Казань" in t["to_city"] for t in kazan.json())
    assert len(kazan.json()) == 1

    cheap = client.get("/api/trips/", params={"max_price": 300}, headers=headers)
    assert all(t["price"] <= 300 for t in cheap.json())


def test_booking_insufficient_seats(client):
    headers = auth_headers(client, *PASSENGER)
    trips = client.get("/api/trips/").json()
    trip = sorted(trips, key=lambda t: t["seats_free"])[0]
    assert trip["seats_free"] < 8
    response = client.post(
        "/api/bookings/", json={"trip_id": trip["id"], "seats": trip["seats_free"] + 1}, headers=headers
    )
    assert response.status_code == 409


def test_driver_cannot_book_own_trip(client):
    headers = auth_headers(client, *DRIVER2)
    trips = client.get("/api/trips/").json()
    own = [t for t in trips if t["driver_name"] == "Сидоров Алексей"][0]
    response = client.post("/api/bookings/", json={"trip_id": own["id"], "seats": 1}, headers=headers)
    assert response.status_code == 403


def test_full_booking_payment_review_flow(client):
    passenger = auth_headers(client, *PASSENGER)
    driver = auth_headers(client, *DRIVER2)

    trip = [t for t in client.get("/api/trips/").json() if t["to_city"] == "Казань"][0]
    booked = client.post("/api/bookings/", json={"trip_id": trip["id"], "seats": 2}, headers=passenger)
    assert booked.status_code == 201, booked.text
    booking_id = booked.json()["id"]
    assert booked.json()["total"] == trip["price"] * 2

    confirmed = client.patch(
        f"/api/bookings/{booking_id}/status", json={"status": "confirmed"}, headers=driver
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"

    payment = client.post("/api/payments/", json={"booking_id": booking_id}, headers=passenger)
    assert payment.status_code == 201, payment.text
    gateway_id = payment.json()["gateway_id"]

    callback = client.post("/api/payments/callback", json={
        "event_id": "test-event-1",
        "gateway_id": gateway_id,
        "result": "success",
    })
    assert callback.status_code == 200
    assert callback.json()["booking_status"] == "paid"

    completed = client.patch(
        f"/api/bookings/{booking_id}/status", json={"status": "completed"}, headers=driver
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    review = client.post("/api/reviews/", json={
        "booking_id": booking_id,
        "rating": 5,
        "text": "Всё понравилось, доехали вовремя",
    }, headers=passenger)
    assert review.status_code == 201, review.text

    profile = client.get(f"/api/reviews/user/{review.json()['target_id']}")
    assert profile.status_code == 200
    assert profile.json()["rating_count"] >= 1

    again = client.post("/api/reviews/", json={
        "booking_id": booking_id, "rating": 4, "text": "Повтор",
    }, headers=passenger)
    assert again.status_code == 409


def test_callback_idempotent(client):
    passenger = auth_headers(client, *PASSENGER)
    driver = auth_headers(client, *DRIVER)
    trip = [t for t in client.get("/api/trips/").json() if t["from_city"] == "Уфа"][0]
    booking = client.post("/api/bookings/", json={"trip_id": trip["id"], "seats": 1}, headers=passenger)
    booking_id = booking.json()["id"]
    client.patch(f"/api/bookings/{booking_id}/status", json={"status": "confirmed"}, headers=driver)
    payment = client.post("/api/payments/", json={"booking_id": booking_id}, headers=passenger)
    gateway_id = payment.json()["gateway_id"]

    first = client.post("/api/payments/callback", json={
        "event_id": "test-event-2", "gateway_id": gateway_id, "result": "success",
    })
    second = client.post("/api/payments/callback", json={
        "event_id": "test-event-2", "gateway_id": gateway_id, "result": "success",
    })
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["message"] == "Событие уже обработано"


def test_review_requires_completed_booking(client):
    passenger = auth_headers(client, *PASSENGER)
    trip = [t for t in client.get("/api/trips/").json() if t["from_city"] == "Уфа"][0]
    booking = client.post("/api/bookings/", json={"trip_id": trip["id"], "seats": 1}, headers=passenger)
    response = client.post("/api/reviews/", json={
        "booking_id": booking.json()["id"], "rating": 5, "text": "Рано",
    }, headers=passenger)
    assert response.status_code == 400


def test_admin_forbidden_for_passenger(client):
    headers = auth_headers(client, *PASSENGER)
    response = client.get("/api/admin/users", headers=headers)
    assert response.status_code == 403


def test_admin_block_user(client):
    admin = auth_headers(client, *ADMIN)
    users = client.get("/api/admin/users", headers=admin).json()
    victim = [u for u in users if u["email"] == "passenger2@poput.ru"][0]

    blocked = client.patch(
        f"/api/admin/users/{victim['id']}/status", json={"status": "blocked"}, headers=admin
    )
    assert blocked.status_code == 200

    login = client.post("/api/auth/login", json={"email": "passenger2@poput.ru", "password": "pass123"})
    assert login.status_code == 403

    unblocked = client.patch(
        f"/api/admin/users/{victim['id']}/status", json={"status": "active"}, headers=admin
    )
    assert unblocked.status_code == 200


def test_admin_documents_verify(client):
    admin = auth_headers(client, *ADMIN)

    # новый водитель подаёт документы — они попадают в очередь на проверку
    new_driver = {
        "email": "driver.new@poput.ru",
        "password": "secret123",
        "full_name": "Новиков Иван",
        "role": "driver",
    }
    created = client.post("/api/auth/register", json=new_driver)
    assert created.status_code == 201, created.text
    driver_id = created.json()["id"]
    driver_headers = auth_headers(client, new_driver["email"], new_driver["password"])
    submitted = client.post(f"/api/users/{driver_id}/documents", json={
        "passport": "9876 543210",
        "license_no": "02 АА 999999",
        "car_model": "Kia Rio",
        "car_plate": "В777АА02",
    }, headers=driver_headers)
    assert submitted.status_code == 201, submitted.text
    doc_id = submitted.json()["id"]

    pending = client.get("/api/admin/documents", headers=admin)
    assert pending.status_code == 200
    assert any(d["id"] == doc_id for d in pending.json())

    verdict = client.patch(
        f"/api/admin/documents/{doc_id}",
        json={"status": "approved", "comment": "Проверено в тесте"},
        headers=admin,
    )
    assert verdict.status_code == 200
    assert verdict.json()["status"] == "approved"


def test_pages_render(client):
    for url in ("/", "/login"):
        response = client.get(url)
        assert response.status_code == 200
        assert "Попутъ" in response.text

