# Лабораторная работа №2. Структура приложения и база данных

Приложение «Попутъ» на FastAPI + SQLModel + SQLite: 28 операций API по шести контекстам.

## Запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Swagger UI: http://127.0.0.1:8000/docs

## Состав

- `main.py` — приложение и подключение маршрутизаторов
- `database.py` — движок SQLite, создание таблиц, сессия
- `models.py` — таблицы `users`, `tokens`, `driver_documents`, `trips`, `bookings`, `payments`, `payment_events`, `reviews`
- `schemas.py` — схемы запросов и ответов
- `security.py` — пароли PBKDF2 и токены
- `deps.py` — текущий пользователь и роли
- `serializers.py` — сборка ответов
- `seed.py` — демонстрационные данные
- `routers/` — маршрутизаторы по контекстам К1–К6
