from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SessionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    binding_id: str
    telegram_chat_id: int
    conversation_id: str | None
    parent_message_id: str | None
    last_user_text: str | None
    updated_at: datetime


class TelegramLinkView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    binding_id: str
    telegram_chat_id: int
    telegram_user_id: int
    telegram_username: str | None
    telegram_first_name: str | None
    active: bool
    linked_at: datetime

