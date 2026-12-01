# Сетевые технологии — практические работы (FastAPI)

Репозиторий с кодом практических работ по дисциплине «Сетевые технологии».

## Ветки по практикам

| Ветка | Работа | Содержание |
|---|---|---|
| `practika-4` | Практика №4 | CRUD-приложение: `todo_crud/`, модели ответов Pydantic, код 201, обработка ошибок 404 |
| `practika-5` | Практика №5 | Шаблоны Jinja2: `todos/`, todo-приложение с HTML-страницами |
| `practika-6` | Практика №6 | Структура проекта: `planner/`, пакеты `models` и `routes`, пользователи и события |
| `practika-7` | Практика №7 | База данных: `planner/` на SQLModel + SQLite |

Ветка `main` содержит сводную версию: все папки сразу, `planner/` — в последней редакции (с базой данных).

## Как посмотреть отдельную практику

```bash
git clone -b practika-4 git@github.com:abrahmanovartem/fastapi.git
```

## Запуск (любая ветка)

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

- практика 4: `cd todo_crud && python -m uvicorn api:app --reload --port 8000`
- практика 5: `cd todos && python -m uvicorn api:app --reload --port 8000`
- практики 6–7: `cd planner && python main.py` — http://127.0.0.1:8080

Документация Swagger UI доступна по адресу `/docs`.
