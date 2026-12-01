# Сетевые технологии — практические работы (FastAPI)

Репозиторий с кодом практических работ по дисциплине «Сетевые технологии».

## Структура

| Папка | Работа | Содержание |
|---|---|---|
| `todos/` | Практика №5 | Шаблоны Jinja2: todo-приложение с HTML-страницами |
| `todo_crud/` | Практика №4 | CRUD-приложение: модели ответов Pydantic, код 201, обработка ошибок 404 |
| `planner/` | Практика №6 | Структура проекта: пакеты `models` и `routes`, регистрация и вход пользователей, события |

## Запуск

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

# практика 4
cd todo_crud && python -m uvicorn api:app --reload --port 8000

# практика 5
cd todos && python -m uvicorn api:app --reload --port 8000

# практика 6
cd planner && python main.py    # http://127.0.0.1:8080
```

Документация Swagger UI доступна по адресу `/docs`.
