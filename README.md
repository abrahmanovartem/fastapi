# Практическая работа №12. Микросервисы в Docker

Платформа «Попутъ» разделена на сервисы по функциональным контекстам. Каждый сервис —
отдельное приложение FastAPI со своей базой SQLite, все собираются из одного образа.

## Сервисы

| Сервис | Порт | База | Ответственность |
|---|---|---|---|
| accounts | 8101 | accounts.db | Пользователи, сессии, документы водителей |
| trips | 8102 | trips.db | Поездки, маршрут, места |
| bookings | 8103 | bookings.db | Брони и их статусы |
| payments | 8104 | payments.db | Платежи и события шлюза |
| reviews | 8105 | reviews.db | Отзывы и рейтинг |
| admin | 8106 | admin.db | Пользователи, документы, журнал действий |
| ui | 8100 | — | Страницы Jinja и прокси к сервисам |

Сервисы общаются по HTTP: проверка токена — запрос к accounts, работа с поездками, бронями
и рейтингом — вызовы внутренних операций `/internal/...`.

## Запуск

```bash
docker build -f Dockerfile -t poput-micro:1.0 .
docker compose -p poput-mono up -d
docker ps
```

Интерфейс: http://127.0.0.1:8100/ — Swagger UI каждого сервиса: `/docs` на его порту.

Учётные записи: `passenger@poput.ru / pass123`, `driver@poput.ru / driver123`,
`admin@poput.ru / admin123`.

## Переменные окружения

`SERVICE_APP` — модуль приложения, `SERVICE_PORT` — порт, `SERVICE_DB` — файл базы,
`ACCOUNTS_URL`, `TRIPS_URL`, `BOOKINGS_URL`, `PAYMENTS_URL`, `REVIEWS_URL`, `ADMIN_URL` —
адреса соседних сервисов внутри сети compose.
