from fastapi import FastAPI

from todo import todo_router

app = FastAPI(
    title="FastAPI Приложение",
    description="Практическая работа №4. Создание CRUD приложения",
)

app.include_router(todo_router)


@app.get("/")
async def welcome() -> dict:
    return {
        "message": "Добро пожаловать"
    }
