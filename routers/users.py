"""К1. Профили и документы водителей."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from database import get_session
from deps import current_user
from models import DriverDocument, User
from schemas import DocumentIn, DocumentRead, UserRead, UserUpdate
from serializers import user_read

router = APIRouter(prefix="/api/users", tags=["К1. Учётные записи"])


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    data: UserUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if user.id != user_id and user.role != "admin":
        raise HTTPException(403, "Можно изменять только свой профиль")
    target = session.get(User, user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(target, key, value)
    session.add(target)
    session.commit()
    session.refresh(target)
    return user_read(target)


@router.post("/{user_id}/documents", response_model=DocumentRead, status_code=201)
def submit_documents(
    user_id: int,
    data: DocumentIn,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if user.id != user_id and user.role != "admin":
        raise HTTPException(403, "Можно отправить только свои документы")
    target = session.get(User, user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    if target.role != "driver":
        raise HTTPException(400, "Документы подаёт только водитель")
    doc = DriverDocument(user_id=user_id, status="pending", **data.model_dump())
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return DocumentRead(**doc.model_dump())


@router.get("/{user_id}/documents", response_model=List[DocumentRead])
def my_documents(
    user_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
):
    if user.id != user_id and user.role != "admin":
        raise HTTPException(403, "Нет доступа к документам")
    docs = session.exec(
        select(DriverDocument)
        .where(DriverDocument.user_id == user_id)
        .order_by(DriverDocument.id.desc())
    ).all()
    return [DocumentRead(**d.model_dump()) for d in docs]
