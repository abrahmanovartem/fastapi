"""Зависимости FastAPI: текущий пользователь и проверка ролей."""
from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlmodel import Session, select

from database import get_session
from models import Token, User
from security import token_hash


def _resolve_token(
    access_token: Optional[str],
    authorization: Optional[str],
) -> Optional[str]:
    """Приоритет у заголовка Authorization, cookie — для браузерных страниц."""
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return access_token


def optional_user(
    access_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
    session: Session = Depends(get_session),
) -> Optional[User]:
    token = _resolve_token(access_token, authorization)
    if not token:
        return None
    row = session.exec(
        select(Token).where(Token.token_hash == token_hash(token))
    ).first()
    if not row:
        return None
    user = session.get(User, row.user_id)
    if not user or user.status != "active":
        return None
    return user


def current_user(user: Optional[User] = Depends(optional_user)) -> User:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется вход в систему",
        )
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Недостаточно прав для выполнения операции",
            )
        return user

    return checker
