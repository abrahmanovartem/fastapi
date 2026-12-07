# Практическая работа №12. Docker-образ

Сборка и запуск платформы «Попутъ» в Docker.

## Сборка и запуск

```bash
docker build -t poput:1.0 .
docker compose -p poput up -d
docker ps
```

Приложение доступно на http://127.0.0.1:8000/, Swagger UI — `/docs`.

База SQLite вынесена на том `poput_data` (путь `/data/poput.db`, переменная `POPUT_DB`), поэтому данные сохраняются между перезапусками контейнера.

Образ: `python:3.12-slim` + зависимости из `requirements.txt`.
