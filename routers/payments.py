"""К4. Оплата и учебный платёжный шлюз."""
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session
from deps import current_user
from models import Booking, Payment, PaymentEvent, User
from schemas import CallbackIn, PaymentIn, PaymentRead

router = APIRouter(prefix="/api/payments", tags=["К4. Оплата"])


def public(p: Payment) -> PaymentRead:
    return PaymentRead(**p.model_dump())


@router.post("/", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
def create_payment(
    data: PaymentIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    booking = session.get(Booking, data.booking_id)
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    if booking.passenger_id != user.id:
        raise HTTPException(403, "Оплатить может только пассажир брони")
    if booking.status != "confirmed":
        raise HTTPException(400, "Оплата возможна после подтверждения водителем")
    if booking.total <= 0:
        raise HTTPException(400, "Стоимость брони равна нулю")

    payment = Payment(
        booking_id=booking.id,
        amount=booking.total,
        status="pending",
        gateway_id=uuid.uuid4().hex,
    )
    session.add(payment)
    session.commit()
    session.refresh(payment)
    return public(payment)


@router.get("/my", response_model=List[PaymentRead])
def my_payments(
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    booking_ids = [
        b.id for b in session.exec(
            select(Booking).where(Booking.passenger_id == user.id)
        ).all()
    ]
    if not booking_ids:
        return []
    rows = session.exec(
        select(Payment).where(Payment.booking_id.in_(booking_ids)).order_by(Payment.id.desc())
    ).all()
    return [public(p) for p in rows]


@router.post("/callback")
def gateway_callback(
    data: CallbackIn,
    session: Session = Depends(get_session),
):
    """Callback учебного платёжного шлюза (идемпотентно по event_id)."""
    if data.result not in ("success", "failed"):
        raise HTTPException(400, "result может быть success или failed")

    processed = session.exec(
        select(PaymentEvent).where(PaymentEvent.event_id == data.event_id)
    ).first()
    if processed:
        return {"message": "Событие уже обработано", "event_id": data.event_id}

    payment = session.exec(
        select(Payment).where(Payment.gateway_id == data.gateway_id)
    ).first()
    if not payment:
        raise HTTPException(404, "Платёж не найден по gateway_id")

    payment.status = "success" if data.result == "success" else "failed"
    session.add(payment)

    booking = session.get(Booking, payment.booking_id)
    if data.result == "success" and booking:
        booking.status = "paid"
        session.add(booking)

    session.add(
        PaymentEvent(event_id=data.event_id, payment_id=payment.id, result=data.result)
    )
    session.commit()

    return {
        "message": "Результат оплаты принят",
        "payment_status": payment.status,
        "booking_status": booking.status if booking else None,
    }
