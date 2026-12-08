"""К1. Учётные записи: регистрация, вход, профиль, документы водителя."""
import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import APIRouter, Cookie, Depends, FastAPI, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlmodel import Field as SField
from sqlmodel import Session, SQLModel, select

from common import current_user, engine, init_db, now, optional_user, get_session

PASSWORD_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PASSWORD_ITERATIONS).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$", 1)
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PASSWORD_ITERATIONS).hex()
    return secrets.compare_digest(check, digest)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = SField(default=None, primary_key=True)
    email: str = SField(index=True, unique=True, max_length=120)
    password_hash: str
    full_name: str = SField(max_length=120)
    phone: str = SField(default="", max_length=30)
    role: str = SField(default="passenger")
    status: str = SField(default="active")
    rating_avg: float = 0.0
    rating_count: int = 0
    created_at: str = SField(default="")

    def public(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "phone": self.phone,
            "role": self.role,
            "status": self.status,
            "rating_avg": self.rating_avg,
            "rating_count": self.rating_count,
            "created_at": self.created_at,
        }


class Token(SQLModel, table=True):
    __tablename__ = "tokens"

    id: Optional[int] = SField(default=None, primary_key=True)
    user_id: int = SField(foreign_key="users.id", index=True)
    token_hash: str = SField(index=True)
    created_at: str = SField(default="")


class DriverDocument(SQLModel, table=True):
    __tablename__ = "driver_documents"

    id: Optional[int] = SField(default=None, primary_key=True)
    user_id: int = SField(foreign_key="users.id", index=True)
    passport: str = ""
    license_no: str = ""
    car_model: str = ""
    car_plate: str = ""
    status: str = "pending"
    comment: str = ""
    created_at: str = SField(default="")

    def public(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "passport": self.passport,
            "license_no": self.license_no,
            "car_model": self.car_model,
            "car_plate": self.car_plate,
            "status": self.status,
            "comment": self.comment,
            "created_at": self.created_at,
        }


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=100)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = ""
    role: str = "passenger"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileIn(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None


class DocumentIn(BaseModel):
    passport: str = Field(min_length=4, max_length=40)
    license_no: str = Field(min_length=4, max_length=40)
    car_model: str = Field(min_length=2, max_length=80)
    car_plate: str = Field(min_length=4, max_length=20)


class StatusIn(BaseModel):
    status: str


class RatingIn(BaseModel):
    rating_count: int
    rating_avg: float


class VerifyIn(BaseModel):
    status: str
    comment: str = ""


router = APIRouter()


def _token_from(authorization: Optional[str], access_token: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return access_token


def local_user(
    session: Session = Depends(get_session),
    authorization: Optional[str] = Header(default=None),
    access_token: Optional[str] = Cookie(default=None),
):
    """Локальная проверка токена: этот сервис сам хранит сессии."""
    token = _token_from(authorization, access_token)
    if not token:
        return None
    row = session.exec(select(Token).where(Token.token_hash == token_hash(token))).first()
    if not row:
        return None
    user = session.get(User, row.user_id)
    if not user or user.status != "active":
        return None
    return user.public()


def current_user_local(user=Depends(local_user)):
    if not user:
        raise HTTPException(401, "Требуется вход в систему")
    return user


def issue_token(session: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    session.add(Token(user_id=user.id, token_hash=token_hash(token), created_at=now().isoformat()))
    session.commit()
    return token



@router.post("/api/auth/register", status_code=201)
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
        created_at=now().isoformat(),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user.public()


@router.post("/api/auth/login")
def login(data: LoginIn, response: Response, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == data.email)).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Неверный email или пароль")
    if user.status != "active":
        raise HTTPException(403, "Учётная запись заблокирована")
    token = issue_token(session, user)
    response.set_cookie("access_token", token, httponly=True, samesite="lax", max_age=86400)
    return {"access_token": token, "token_type": "bearer", "user": user.public()}


@router.post("/api/auth/logout")
def logout(
    response: Response,
    session: Session = Depends(get_session),
    authorization: Optional[str] = Header(default=None),
    access_token: Optional[str] = Cookie(default=None),
):
    token = access_token
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if token:
        row = session.exec(select(Token).where(Token.token_hash == token_hash(token))).first()
        if row:
            session.delete(row)
            session.commit()
    response.delete_cookie("access_token")
    return {"message": "Выход выполнен"}


@router.get("/api/auth/me")
def me(user: dict = Depends(current_user_local)):
    return user


@router.patch("/api/users/{user_id}")
def update_profile(
    user_id: int,
    data: ProfileIn,
    session: Session = Depends(get_session),
    user: dict = Depends(current_user_local),
):
    if user["id"] != user_id and user["role"] != "admin":
        raise HTTPException(403, "Можно менять только свой профиль")
    row = session.get(User, user_id)
    if not row:
        raise HTTPException(404, "Пользователь не найден")
    if data.full_name:
        row.full_name = data.full_name
    if data.phone is not None:
        row.phone = data.phone
    session.add(row)
    session.commit()
    session.refresh(row)
    return row.public()


@router.post("/api/users/{user_id}/documents", status_code=201)
def submit_documents(
    user_id: int,
    data: DocumentIn,
    session: Session = Depends(get_session),
    user: dict = Depends(current_user_local),
):
    if user["id"] != user_id:
        raise HTTPException(403, "Документы подаёт сам водитель")
    if user["role"] != "driver":
        raise HTTPException(400, "Документы подаёт только водитель")
    doc = DriverDocument(
        user_id=user_id,
        passport=data.passport,
        license_no=data.license_no,
        car_model=data.car_model,
        car_plate=data.car_plate,
        status="pending",
        created_at=now().isoformat(),
    )
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc.public()


@router.get("/api/users/{user_id}/documents", response_model=List[dict])
def my_documents(user_id: int, session: Session = Depends(get_session), user: dict = Depends(current_user_local)):
    if user["id"] != user_id and user["role"] != "admin":
        raise HTTPException(403, "Чужие документы недоступны")
    rows = session.exec(select(DriverDocument).where(DriverDocument.user_id == user_id)).all()
    return [d.public() for d in rows]


# ---------------- внутренние операции для других сервисов ----------------
@router.get("/internal/users")
def list_users(session: Session = Depends(get_session)):
    return [u.public() for u in session.exec(select(User)).all()]


@router.patch("/internal/users/{user_id}/status")
def set_status(user_id: int, data: StatusIn, session: Session = Depends(get_session)):
    if data.status not in ("active", "blocked"):
        raise HTTPException(400, "Статус может быть active или blocked")
    row = session.get(User, user_id)
    if not row:
        raise HTTPException(404, "Пользователь не найден")
    row.status = data.status
    session.add(row)
    session.commit()
    session.refresh(row)
    return row.public()


@router.get("/internal/users/{user_id}")
def get_user(user_id: int, session: Session = Depends(get_session)):
    row = session.get(User, user_id)
    if not row:
        raise HTTPException(404, "Пользователь не найден")
    return row.public()


@router.get("/internal/users/{user_id}/documents")
def user_documents(user_id: int, session: Session = Depends(get_session)):
    rows = session.exec(select(DriverDocument).where(DriverDocument.user_id == user_id)).all()
    return [d.public() for d in rows]


@router.post("/internal/users/{user_id}/rating")
def set_rating(user_id: int, data: RatingIn, session: Session = Depends(get_session)):
    row = session.get(User, user_id)
    if not row:
        raise HTTPException(404, "Пользователь не найден")
    row.rating_count = data.rating_count
    row.rating_avg = data.rating_avg
    session.add(row)
    session.commit()
    return row.public()


@router.get("/internal/documents")
def pending_documents(status_: Optional[str] = "pending", session: Session = Depends(get_session)):
    query = select(DriverDocument)
    if status_:
        query = query.where(DriverDocument.status == status_)
    return [d.public() for d in session.exec(query).all()]


@router.patch("/internal/documents/{doc_id}")
def verify_document(doc_id: int, data: VerifyIn, session: Session = Depends(get_session)):
    if data.status not in ("approved", "rejected"):
        raise HTTPException(400, "Статус может быть approved или rejected")
    doc = session.get(DriverDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Документ не найден")
    doc.status = data.status
    doc.comment = data.comment
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc.public()


def seed() -> None:
    with Session(engine) as session:
        if session.exec(select(User)).first():
            return
        data = [
            ("admin@poput.ru", "admin123", "Администратор", "admin", 0.0, 0),
            ("driver@poput.ru", "driver123", "Иванов Пётр", "driver", 4.8, 5),
            ("driver2@poput.ru", "driver123", "Сидоров Алексей", "driver", 4.6, 3),
            ("passenger@poput.ru", "pass123", "Абрахманов Артём", "passenger", 5.0, 2),
            ("passenger2@poput.ru", "pass123", "Петрова Мария", "passenger", 4.9, 4),
        ]
        for email, pwd, name, role, rating, count in data:
            session.add(User(
                email=email, password_hash=hash_password(pwd), full_name=name,
                role=role, rating_avg=rating, rating_count=count, created_at=now().isoformat(),
            ))
            session.commit()
        for uid in (2, 3):
            session.add(DriverDocument(
                user_id=uid, passport="1234 567890", license_no=f"02 АА {100000 + uid}",
                car_model="Hyundai Solaris", car_plate=f"А{uid}23ВС02",
                status="approved", comment="Документы проверены", created_at=now().isoformat(),
            ))
        session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed()
    yield


app = FastAPI(title="Попутъ. К1. Учётные записи", lifespan=lifespan)
app.include_router(router)




