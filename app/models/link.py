from datetime import datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class TelegramLink(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid4()))
    binding_id: str
    telegram_chat_id: int
    telegram_user_id: int
    telegram_username: str | None = None
    telegram_first_name: str | None = None
    active: bool = True
    linked_at: datetime = Field(default_factory=datetime.utcnow)
