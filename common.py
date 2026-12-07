"""Общие части микросервисов: подключение БД и проверка токена через сервис учётных записей."""
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlmodel import Session, SQLModel, create_engine

ACCOUNTS_URL = os.getenv("ACCOUNTS_URL", "http://127.0.0.1:8101")
SERVICE_DB = Path(os.getenv("SERVICE_DB", "service.db")).resolve()
SERVICE_DB.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{SERVICE_DB.as_posix()}",
    connect_args={"check_same_thread": False},
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session


async def _fetch_me(authorization: Optional[str], access_token: Optional[str]):
    headers = {"Authorization": authorization} if authorization else {}
    cookies = {"access_token": access_token} if access_token else {}
    try:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            response = await client.get(
                f"{ACCOUNTS_URL}/api/auth/me", headers=headers, cookies=cookies
            )
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    return response.json()


async def optional_user(
    authorization: Optional[str] = Header(default=None),
    access_token: Optional[str] = Cookie(default=None),
):
    """Текущий пользователь по токену (заголовок приоритетнее cookie)."""
    return await _fetch_me(authorization, access_token)


async def current_user(user=Depends(optional_user)):
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Требуется вход в систему"
        )
    return user


def require_roles(*roles: str):
    async def checker(user=Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Недостаточно прав"
            )
        return user

    return checker


async def get_json(url: str, **kwargs):
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        response = await client.get(url, **kwargs)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


async def post_json(url: str, **kwargs):
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        response = await client.post(url, **kwargs)
    response.raise_for_status()
    return response.json()


async def patch_json(url: str, **kwargs):
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        response = await client.patch(url, **kwargs)
    response.raise_for_status()
    return response.json()


