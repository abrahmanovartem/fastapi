"""К6. Администрирование: пользователи и документы водителей."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from database import get_session
from deps import require_roles
from models import DriverDocument, User
from schemas import DocumentRead, DocumentVerify, StatusUpdate, UserRead
from serializers import user_read

router = APIRouter(prefix="/api/admin", tags=["К6. Администрирование"])


@router.get("/users", response_model=list[UserRead])
def list_users(
    role: Optional[str] = None,
    status_: Optional[str] = None,
    q: Optional[str] = None,
    session: Session = Depends(get_session),
    admin: User = Depends(require_roles("admin")),
):
    query = select(User)
    if role:
        query = query.where(User.role == role)
    if status_:
        query = query.where(User.status == status_)
    users = session.exec(query.order_by(User.id)).all()
    if q:
        needle = q.lower()
        users = [
            u for u in users
            if needle in u.full_name.lower() or needle in u.email.lower()
        ]
    return [user_read(u) for u in users]


@router.patch("/users/{user_id}/status", response_model=UserRead)
def set_user_status(
    user_id: int,
    data: StatusUpdate,
    session: Session = Depends(get_session),
    admin: User = Depends(require_roles("admin")),
):
    if data.status not in ("active", "blocked"):
        raise HTTPException(400, "Статус может быть active или blocked")
    target = session.get(User, user_id)
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    if target.id == admin.id:
        raise HTTPException(400, "Нельзя заблокировать самого себя")
    target.status = data.status
    session.add(target)
    session.commit()
    session.refresh(target)
    return user_read(target)


@router.get("/documents", response_model=list[DocumentRead])
def pending_documents(
    status_: Optional[str] = "pending",
    session: Session = Depends(get_session),
    admin: User = Depends(require_roles("admin")),
):
    query = select(DriverDocument)
    if status_:
        query = query.where(DriverDocument.status == status_)
    docs = session.exec(query.order_by(DriverDocument.id.desc())).all()
    return [DocumentRead(**d.model_dump()) for d in docs]


@router.patch("/documents/{doc_id}", response_model=DocumentRead)
def verify_document(
    doc_id: int,
    data: DocumentVerify,
    session: Session = Depends(get_session),
    admin: User = Depends(require_roles("admin")),
):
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
    return DocumentRead(**doc.model_dump())
