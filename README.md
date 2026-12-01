# Практическая работа №8 — нереляционная база данных (MongoDB + Beanie)

Планировщик событий переведён на MongoDB: документы Beanie, инициализация базы
через `init_beanie`, универсальный класс `Database` с CRUD-операциями.

```bash
# 1. запустить MongoDB (порт 27017)
mongod --dbpath <каталог данных> --port 27017

# 2. установить зависимости
cd planner
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt

# 3. указать адрес базы
copy .env.example .env

# 4. запустить приложение
python main.py
```

Swagger UI: http://127.0.0.1:8080/docs
