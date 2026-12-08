"""Запуск семи сервисов «Попутъ» на свободных портах с временными базами.

Тесты поднимают реальные процессы uvicorn (каждый сервис — свой порт и свой файл
SQLite), поэтому проверяют и HTTP-взаимодействие сервисов, и прокси интерфейса.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import time

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TMP = ROOT / ".test-data"
if TMP.exists():
    shutil.rmtree(TMP)
TMP.mkdir(parents=True)

ACCOUNTS = "http://127.0.0.1:8301"
TRIPS = "http://127.0.0.1:8302"
BOOKINGS = "http://127.0.0.1:8303"
PAYMENTS = "http://127.0.0.1:8304"
REVIEWS = "http://127.0.0.1:8305"
ADMIN = "http://127.0.0.1:8306"
UI = "http://127.0.0.1:8300"

SERVICES = [
    ("accounts", 8301, {}),
    ("trips", 8302, {"ACCOUNTS_URL": ACCOUNTS}),
    ("bookings", 8303, {"TRIPS_URL": TRIPS, "ACCOUNTS_URL": ACCOUNTS}),
    ("payments", 8304, {"BOOKINGS_URL": BOOKINGS, "ACCOUNTS_URL": ACCOUNTS}),
    ("reviews", 8305, {"BOOKINGS_URL": BOOKINGS, "TRIPS_URL": TRIPS, "ACCOUNTS_URL": ACCOUNTS}),
    ("admin", 8306, {"ACCOUNTS_URL": ACCOUNTS}),
]

URLS = {
    "accounts": ACCOUNTS,
    "trips": TRIPS,
    "bookings": BOOKINGS,
    "payments": PAYMENTS,
    "reviews": REVIEWS,
    "admin": ADMIN,
    "ui": UI,
}


def _wait_ready(url: str, timeout: float = 40.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{url}/docs", timeout=2.0, trust_env=False).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"сервис {url} не запустился")


@pytest.fixture(scope="session")
def services():
    """Поднимает сервисы и интерфейс, останавливает их после тестов."""
    procs = []
    env_base = {**os.environ, "PYTHONPATH": str(ROOT)}
    try:
        for name, port, extra in SERVICES:
            env = {
                **env_base,
                "SERVICE_DB": str(TMP / f"{name}.db"),
                **extra,
            }
            log = open(TMP / f"{name}.log", "w", encoding="utf-8")
            procs.append(subprocess.Popen(
                [sys.executable, "-m", "uvicorn", f"{name}:app", "--port", str(port)],
                cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT,
            ))
            try:
                _wait_ready(f"http://127.0.0.1:{port}")
            except RuntimeError:
                log.flush()
                print((TMP / f"{name}.log").read_text(encoding="utf-8")[-3000:])
                raise

        ui_env = {
            **env_base,
            "SERVICE_DB": str(TMP / "ui.db"),
            "ACCOUNTS_URL": ACCOUNTS,
            "TRIPS_URL": TRIPS,
            "BOOKINGS_URL": BOOKINGS,
            "PAYMENTS_URL": PAYMENTS,
            "REVIEWS_URL": REVIEWS,
            "ADMIN_URL": ADMIN,
        }
        procs.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "ui:app", "--port", "8300"],
            cwd=str(ROOT), env=ui_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ))
        _wait_ready(UI)

        yield URLS
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


@pytest.fixture
def client():
    """Клиент с собственными cookie для каждого теста."""
    with httpx.Client(timeout=10.0, trust_env=False) as http:
        yield http


def login(client: httpx.Client, base: str, email: str, password: str) -> dict:
    response = client.post(f"{base}/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def headers(email: str, password: str) -> dict:
    """Токен для запросов от имени пользователя (без cookie)."""
    with httpx.Client(timeout=10.0, trust_env=False) as http:
        data = login(http, ACCOUNTS, email, password)
    return {"Authorization": f"Bearer {data['access_token']}"}




