from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class BindingCreate(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=120,
        description="绑定名称。用于后台展示。",
        examples=["my-telegram-bot"],
    )
    librechat_base_url: HttpUrl = Field(
        description="LibreChat API 根地址。",
        examples=["http://127.0.0.1:3080"],
    )
    librechat_email: str | None = Field(
        default=None,
        min_length=3,
        max_length=255,
        description="可选。仅用于展示和排查，不参与鉴权。",
        examples=["user@example.com"],
    )
    librechat_token: str = Field(
        min_length=10,
        max_length=4096,
        description="通过 LibreChat /api/auth/login 获取到的 token。",
        examples=["eyJhbGciOi..."],
    )
    telegram_bot_token: str = Field(
        min_length=10,
        max_length=255,
        description="Telegram BotFather 签发的 bot token。",
        examples=["123456:ABCDEF..."],
    )
    endpoint: str = Field(
        min_length=1,
        max_length=120,
        description="LibreChat endpoint 名称。普通模型通常是 OpenRouter，agent 模式是 agents。",
        examples=["OpenRouter"],
    )
    endpoint_type: str = Field(
        default="custom",
        min_length=1,
        max_length=120,
        description="endpoint 类型。普通模型通常是 custom，agent 模式是 agents。",
        examples=["custom"],
    )
    model: str = Field(
        min_length=1,
        max_length=255,
        description="模型名。",
        examples=["openrouter/auto"],
    )
    agent_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        description="可选。填写后会走 LibreChat agents 模式。",
        examples=["agent_xxx"],
    )
    active: bool = True


class BindingUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    librechat_base_url: HttpUrl | None = None
    librechat_email: str | None = Field(default=None, min_length=3, max_length=255)
    librechat_token: str | None = Field(
        default=None,
        min_length=10,
        max_length=4096,
        description="新的 LibreChat token。用于换 token 或修复过期 token。",
    )
    telegram_bot_token: str | None = Field(default=None, min_length=10, max_length=255)
    endpoint: str | None = Field(default=None, min_length=1, max_length=120)
    endpoint_type: str | None = Field(default=None, min_length=1, max_length=120)
    model: str | None = Field(default=None, min_length=1, max_length=255)
    agent_id: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool | None = None


class BindingView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    librechat_base_url: str
    librechat_user_id: str
    librechat_email: str
    telegram_bot_id: int
    telegram_bot_username: str | None
    endpoint: str
    endpoint_type: str
    model: str
    agent_id: str | None
    active: bool
    last_update_id: int | None
    created_at: datetime
    updated_at: datetime


class BindingSecretView(BaseModel):
    binding_id: str
    masked_telegram_bot_token: str
    masked_librechat_email: str
    endpoint: str
    endpoint_type: str
    model: str
    agent_id: str | None


class BindingCreateView(BaseModel):
    binding_id: str
    librechat_user_id: str
    message: str


class GatewayLoginRequest(BaseModel):
    librechat_base_url: HttpUrl
    librechat_email: str = Field(min_length=3, max_length=255)
    librechat_password: str = Field(min_length=1, max_length=255)


class GatewaySessionView(BaseModel):
    librechat_base_url: str
    librechat_email: str
    librechat_user_id: str


class WebBindingCreate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    telegram_bot_token: str = Field(min_length=10, max_length=255)
    model: str = Field(min_length=1, max_length=255)
    agent_id: str | None = Field(default=None, min_length=1, max_length=120)
    active: bool = True


BindingCreate.model_config = ConfigDict(
    json_schema_extra={
        "example": {
            "name": "my-telegram-bot",
            "librechat_base_url": "http://127.0.0.1:3080",
            "librechat_email": "user@example.com",
            "librechat_token": "eyJhbGciOi...",
            "telegram_bot_token": "123456:ABCDEF...",
            "endpoint": "OpenRouter",
            "endpoint_type": "custom",
            "model": "openrouter/auto",
            "agent_id": None,
            "active": True,
        }
    }
)

BindingUpdate.model_config = ConfigDict(
    json_schema_extra={
        "example": {
            "model": "openrouter/auto",
            "librechat_token": "eyJhbGciOi...new",
            "active": True,
        }
    }
)

GatewayLoginRequest.model_config = ConfigDict(
    json_schema_extra={
        "example": {
            "librechat_base_url": "http://127.0.0.1:3080",
            "librechat_email": "user@example.com",
            "librechat_password": "your-password",
        }
    }
)

WebBindingCreate.model_config = ConfigDict(
    json_schema_extra={
        "example": {
            "name": "my-telegram-bot",
            "telegram_bot_token": "123456:ABCDEF...",
            "model": "openrouter/auto",
            "agent_id": None,
            "active": True,
        }
    }
)
