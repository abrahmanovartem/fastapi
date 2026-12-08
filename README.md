# Попутъ

Платформа для поиска и организации совместных автомобильных поездок: водители публикуют
поездки, пассажиры бронируют и оплачивают места, оставляют отзывы; администратор проверяет
документы водителей и управляет пользователями.

Приложение разделено на микросервисы: `accounts`, `trips`, `bookings`, `payments`, `reviews`,
`admin` и сервис интерфейса `ui`. Обмен — по HTTP, у каждого сервиса своя база SQLite.

## Запуск

```bash
docker compose up -d --build
```

Интерфейс: http://127.0.0.1:8100 — вход `passenger@poput.ru` / `pass123`,
`driver@poput.ru` / `driver123`, `admin@poput.ru` / `admin123`.

Swagger сервисов: `/docs` на портах 8101–8106.

## Тесты

```bash
pip install -r requirements-dev.txt
python -m pytest tests -v
```
