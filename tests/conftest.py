"""Общие фикстуры тестов: отдельная база данных и клиент приложения."""
import os
import pathlib
import tempfile

# База для тестов создаётся во временном каталоге до импорта приложения
_TMP = tempfile.mkdtemp(prefix="poput_tests_")
os.environ["POPUT_DB"] = str(pathlib.Path(_TMP) / "test.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    """Клиент с запущенным приложением: при старте создаются таблицы и демо-данные."""
    with TestClient(app) as test_client:
        yield test_client


def login_token(client, email: str, password: str) -> str:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_headers(client, email: str, password: str) -> dict:
    return {"Authorization": f"Bearer {login_token(client, email, password)}"}
