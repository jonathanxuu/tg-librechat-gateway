from datetime import datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class ChatSession(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid4()))
    binding_id: str
    telegram_chat_id: int
    conversation_id: str | None = None
    parent_message_id: str | None = None
    last_user_text: str | None = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)
