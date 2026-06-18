from datetime import datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class Binding(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    librechat_base_url: str
    librechat_user_id: str
    librechat_email: str
    librechat_token_encrypted: str
    telegram_bot_token_encrypted: str
    telegram_bot_id: int
    telegram_bot_username: str | None = None
    endpoint: str
    endpoint_type: str = "custom"
    model: str
    agent_id: str | None = None
    active: bool = True
    last_update_id: int | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
