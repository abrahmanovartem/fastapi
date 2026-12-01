import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from database.connection import conn
from routes.events import event_router
from routes.users import user_router

app = FastAPI(
    title="Планировщик событий",
    description="Практическая работа №7. Подключение к реляционной базе данных",
)

app.include_router(user_router, prefix="/user")
app.include_router(event_router, prefix="/event")


@app.on_event("startup")
def on_startup():
    conn()


@app.get("/")
async def home():
    return RedirectResponse(url="/event/")


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8080, reload=True)
