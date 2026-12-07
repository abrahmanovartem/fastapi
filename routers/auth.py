"""К1. Регистрация, вход, выход и текущий пользователь."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from database import get_session
from deps import current_user
from models import Token, User
from schemas import LoginIn, RegisterIn, TokenOut, UserRead
from serializers import user_read
from security import hash_password, new_token, token_hash, verify_password

router = APIRouter(prefix="/api/auth", tags=["К1. Учётные записи"])

COOKIE = "access_token"


def _public(user: User) -> UserRead:
    return user_read(user)


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, session: Session = Depends(get_session)):
    if data.role not in ("passenger", "driver"):
        raise HTTPException(400, "Роль может быть passenger или driver")
    if session.exec(select(User).where(User.email == data.email)).first():
        raise HTTPException(409, "Пользователь с таким email уже зарегистрирован")
    user = User(
        email=str(data.email),
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        phone=data.phone,
        role=data.role,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return _public(user)


@router.post("/login", response_model=TokenOut)
def login(
    data: LoginIn,
    response: Response,
    session: Session = Depends(get_session),
):
    user = session.exec(select(User).where(User.email == data.email)).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Неверный email или пароль")
    if user.status != "active":
        raise HTTPException(403, "Учётная запись заблокирована")

    token = new_token()
    session.add(Token(user_id=user.id, token_hash=token_hash(token)))
    session.commit()

    response.set_cookie(
        COOKIE, token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7
    )
    return TokenOut(access_token=token, user=_public(user))


@router.post("/logout")
def logout(
    response: Response,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    rows = session.exec(select(Token).where(Token.user_id == user.id)).all()
    for row in rows:
        session.delete(row)
    session.commit()
    response.delete_cookie(COOKIE)
    return {"message": "Сессия завершена"}


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(current_user)):
    return _public(user)
