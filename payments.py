"""К4. Оплата: создание платежа, список, callback учебного шлюза."""
import os
import uuid
from contextlib import asynccontextmanager
from typing import List

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel
from sqlmodel import Field as SField
from sqlmodel import Session, SQLModel, select

from common import current_user, engine, get_json, get_session, init_db, now, post_json

BOOKINGS_URL = os.getenv("BOOKINGS_URL", "http://127.0.0.1:8103")


class Payment(SQLModel, table=True):
    __tablename__ = "payments"

    id: int | None = SField(default=None, primary_key=True)
    booking_id: int = SField(index=True)
    amount: int = 0
    status: str = "pending"
    gateway_id: str = SField(index=True, default="")
    created_at: str = ""


class PaymentEvent(SQLModel, table=True):
    __tablename__ = "payment_events"

    id: int | None = SField(default=None, primary_key=True)
    payment_id: int = SField(index=True)
    event_id: str = SField(index=True, unique=True)
    result: str = ""
    created_at: str = ""


class PaymentIn(BaseModel):
    booking_id: int


class CallbackIn(BaseModel):
    event_id: str
    gateway_id: str
    result: str


router = APIRouter()


def as_public(p: Payment) -> dict:
    return {
        "id": p.id,
        "booking_id": p.booking_id,
        "amount": p.amount,
        "status": p.status,
        "gateway_id": p.gateway_id,
        "created_at": p.created_at,
    }


@router.post("/api/payments/", status_code=201)
async def create_payment(data: PaymentIn, session: Session = Depends(get_session), user: dict = Depends(current_user)):
    booking = await get_json(f"{BOOKINGS_URL}/internal/bookings/{data.booking_id}")
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    if booking["passenger_id"] != user["id"]:
        raise HTTPException(403, "Оплатить может только пассажир брони")
    if booking["status"] != "confirmed":
        raise HTTPException(400, "Оплата возможна после подтверждения водителем")
    if booking["total"] <= 0:
        raise HTTPException(400, "Стоимость брони равна нулю")
    payment = Payment(
        booking_id=booking["id"],
        amount=booking["total"],
        status="pending",
        gateway_id=uuid.uuid4().hex,
        created_at=now().isoformat(),
    )
    session.add(payment)
    session.commit()
    session.refresh(payment)
    return as_public(payment)


@router.get("/api/payments/my", response_model=List[dict])
async def my_payments(session: Session = Depends(get_session), user: dict = Depends(current_user)):
    bookings = await get_json(
        f"{BOOKINGS_URL}/internal/bookings", params={"passenger_id": user["id"]}
    )
    ids = [b["id"] for b in bookings]
    if not ids:
        return []
    rows = session.exec(
        select(Payment).where(Payment.booking_id.in_(ids)).order_by(Payment.id.desc())
    ).all()
    return [as_public(p) for p in rows]


@router.post("/api/payments/callback")
async def gateway_callback(data: CallbackIn, session: Session = Depends(get_session)):
    if data.result not in ("success", "failed"):
        raise HTTPException(400, "result может быть success или failed")
    if session.exec(select(PaymentEvent).where(PaymentEvent.event_id == data.event_id)).first():
        return {"message": "Событие уже обработано", "event_id": data.event_id}
    payment = session.exec(select(Payment).where(Payment.gateway_id == data.gateway_id)).first()
    if not payment:
        raise HTTPException(404, "Платёж не найден по gateway_id")
    payment.status = "success" if data.result == "success" else "failed"
    session.add(payment)
    booking_status = None
    if data.result == "success":
        try:
            booking = await post_json(
                f"{BOOKINGS_URL}/internal/bookings/{payment.booking_id}/status",
                json={"status": "paid"},
            )
            booking_status = booking["status"]
        except Exception:
            booking_status = None
    session.add(PaymentEvent(
        payment_id=payment.id, event_id=data.event_id,
        result=data.result, created_at=now().isoformat(),
    ))
    session.commit()
    return {"message": "Результат оплаты принят", "payment_status": payment.status, "booking_status": booking_status}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Попутъ. К4. Оплата", lifespan=lifespan)
app.include_router(router)

