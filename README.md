# Сетевые технологии — проект «Попутъ»

Платформа для поиска и организации совместных автомобильных поездок.
Проект реализован **как набор микросервисов**: каждый функциональный контекст — отдельное
приложение FastAPI со своей базой SQLite, плюс сервис интерфейса.

## Сервисы

| Сервис | Файл | Порт | База | Ответственность |
|---|---|---|---|---|
| accounts | `accounts.py` | 8101 | accounts.db | пользователи, сессии, документы водителей |
| trips | `trips.py` | 8102 | trips.db | поездки, маршрут, свободные места |
| bookings | `bookings.py` | 8103 | bookings.db | брони и их статусы |
| payments | `payments.py` | 8104 | payments.db | платежи и события шлюза |
| reviews | `reviews.py` | 8105 | reviews.db | отзывы и рейтинг |
| admin | `admin.py` | 8106 | admin.db | пользователи, верификация, журнал действий |
| ui | `ui.py` | 8100 | — | страницы Jinja2 и прокси запросов к сервисам |

Сервисы общаются по HTTP: проверка токена — запрос к `accounts`, работа с поездками, бронями
и рейтингом — внутренние операции `/internal/...`. `common.py` содержит подключение БД и
проверку пользователя через сервис учётных записей.

## Запуск в Docker

```bash
docker build -t poput-micro:1.0 .
docker compose -p poput-mono up -d
docker ps
```

Интерфейс: http://127.0.0.1:8100/ — Swagger каждого сервиса: `/docs` на его порту.

## Локальный запуск без Docker

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

uvicorn accounts:app --port 8101
uvicorn trips:app --port 8102
uvicorn bookings:app --port 8103
uvicorn payments:app --port 8104
uvicorn reviews:app --port 8105
uvicorn admin:app --port 8106
uvicorn ui:app --port 8100
```

Переменные окружения: `SERVICE_DB` (путь к файлу базы), `ACCOUNTS_URL`, `TRIPS_URL`,
`BOOKINGS_URL`, `PAYMENTS_URL`, `REVIEWS_URL`, `ADMIN_URL`.

## Тесты

Тесты поднимают все семь сервисов на портах 8300–8306 с временными базами и проверяют
HTTP-взаимодействие, права доступа и сквозной сценарий бронирования и оплаты.

```bash
pip install -r requirements-dev.txt
python -m pytest tests -v --html=reports/report.html --self-contained-html
```

## Учётные записи

`passenger@poput.ru / pass123`, `driver@poput.ru / driver123`,
`driver2@poput.ru / driver123`, `admin@poput.ru / admin123`.
