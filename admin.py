"""К6. Администрирование: пользователи, документы, журнал действий."""
import os
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel
from sqlmodel import Field as SField
from sqlmodel import Session, SQLModel, select

from common import engine, get_json, get_session, init_db, now, patch_json, require_roles

ACCOUNTS_URL = os.getenv("ACCOUNTS_URL", "http://127.0.0.1:8101")


class AdminAction(SQLModel, table=True):
    __tablename__ = "admin_actions"

    id: int | None = SField(default=None, primary_key=True)
    admin_id: int = SField(index=True)
    action: str = ""
    target: str = ""
    created_at: str = ""


class StatusIn(BaseModel):
    status: str


class VerifyIn(BaseModel):
    status: str
    comment: str = ""


router = APIRouter()


def log_action(session: Session, admin_id: int, action: str, target: str) -> None:
    session.add(AdminAction(admin_id=admin_id, action=action, target=target, created_at=now().isoformat()))
    session.commit()


@router.get("/api/admin/users", response_model=List[dict])
async def list_users(
    role: Optional[str] = None,
    q: Optional[str] = None,
    session: Session = Depends(get_session),
    admin: dict = Depends(require_roles("admin")),
):
    users = await get_json(f"{ACCOUNTS_URL}/internal/users")
    if role:
        users = [u for u in users if u["role"] == role]
    if q:
        needle = q.lower()
        users = [u for u in users if needle in u["full_name"].lower() or needle in u["email"].lower()]
    return users


@router.patch("/api/admin/users/{user_id}/status")
async def set_user_status(
    user_id: int,
    data: StatusIn,
    session: Session = Depends(get_session),
    admin: dict = Depends(require_roles("admin")),
):
    if data.status not in ("active", "blocked"):
        raise HTTPException(400, "Статус может быть active или blocked")
    if user_id == admin["id"]:
        raise HTTPException(400, "Нельзя заблокировать самого себя")
    user = await patch_json(f"{ACCOUNTS_URL}/internal/users/{user_id}/status", json={"status": data.status})
    log_action(session, admin["id"], f"status:{data.status}", f"user:{user_id}")
    return user


@router.get("/api/admin/documents", response_model=List[dict])
async def pending_documents(
    status_: Optional[str] = "pending",
    admin: dict = Depends(require_roles("admin")),
):
    query = f"?status_={status_}" if status_ else ""
    return await get_json(f"{ACCOUNTS_URL}/internal/documents{query}")


@router.patch("/api/admin/documents/{doc_id}")
async def verify_document(
    doc_id: int,
    data: VerifyIn,
    session: Session = Depends(get_session),
    admin: dict = Depends(require_roles("admin")),
):
    if data.status not in ("approved", "rejected"):
        raise HTTPException(400, "Статус может быть approved или rejected")
    doc = await patch_json(
        f"{ACCOUNTS_URL}/internal/documents/{doc_id}",
        json={"status": data.status, "comment": data.comment},
    )
    log_action(session, admin["id"], f"document:{data.status}", f"doc:{doc_id}")
    return doc


@router.get("/api/admin/actions", response_model=List[dict])
def actions(
    session: Session = Depends(get_session),
    admin: dict = Depends(require_roles("admin")),
):
    rows = session.exec(select(AdminAction).order_by(AdminAction.id.desc())).all()
    return [
        {"id": a.id, "admin_id": a.admin_id, "action": a.action, "target": a.target, "created_at": a.created_at}
        for a in rows
    ]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Попутъ. К6. Администрирование", lifespan=lifespan)
app.include_router(router)
