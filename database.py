"""Подключение к базе данных SQLite."""
import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("POPUT_DB", BASE_DIR / "poput.db"))

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
)


def init_db() -> None:
    """Создаёт таблицы. Вызывается после импорта моделей."""
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
