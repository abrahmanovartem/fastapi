# Практическая работа №7 — подключение к реляционной базе данных

Тема: «Подключение к реляционной базе данных». Планировщик событий
переведён на SQLite через SQLModel: таблица создаётся автоматически,
все операции выполняются через сессии.

```bash
cd planner
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Swagger UI: http://127.0.0.1:8080/docs

Файл базы `planner.db` создаётся автоматически при первом запуске.
