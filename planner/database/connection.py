from sqlmodel import Session, SQLModel, create_engine

from models.events import Event  # noqa: F401  (регистрирует таблицу в metadata)

# Файл базы данных создаётся автоматически в папке проекта
database_file = "planner.db"
database_connection_string = f"sqlite:///{database_file}"
connect_args = {"check_same_thread": False}

# Движок базы данных
engine = create_engine(database_connection_string, echo=True, connect_args=connect_args)


def conn():
    """Создаёт таблицы при старте приложения."""
    SQLModel.metadata.create_all(engine)


def get_session():
    """Выдаёт сессию базы данных (используется через Depends)."""
    with Session(engine) as session:
        yield session
