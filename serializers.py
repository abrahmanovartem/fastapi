"""Общие функции представления объектов."""
from models import User
from schemas import UserRead


def user_read(user: User) -> UserRead:
    """Собирает ответ по профилю, не полагаясь на model_dump."""
    return UserRead(
        id=user.id,
        email=str(user.email),
        full_name=user.full_name,
        phone=user.phone,
        role=user.role,
        status=user.status,
        rating_avg=user.rating_avg,
        rating_count=user.rating_count,
        created_at=user.created_at,
    )
