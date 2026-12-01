from typing import List

from beanie import Document
from pydantic import BaseModel


class Event(Document):
    title: str
    image: str
    description: str
    tags: List[str]
    location: str

    class Settings:
        name = "events"


class EventUpdate(BaseModel):
    title: str | None = None
    image: str | None = None
    description: str | None = None
    tags: List[str] | None = None
    location: str | None = None
