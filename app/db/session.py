from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import get_settings


settings = get_settings()


def _normalize_database_url(database_url: str) -> str:
    if database_url.startswith("mongodb://") or database_url.startswith("mongodb+srv://"):
        return database_url
    return "mongodb://127.0.0.1:27017/librechat_telegram_gateway"


def _parse_database_name(database_url: str) -> str:
    candidate = database_url.rsplit("/", maxsplit=1)[-1]
    if not candidate or "?" in candidate:
        candidate = candidate.split("?", maxsplit=1)[0]
    return candidate or "librechat_telegram_gateway"


normalized_database_url = _normalize_database_url(settings.database_url)
client = AsyncIOMotorClient(normalized_database_url)
database = client[_parse_database_name(normalized_database_url)]


async def init_db() -> None:
    await database.bindings.create_index("id", unique=True)
    await database.bindings.create_index("librechat_user_id", unique=True)
    await database.bindings.create_index("telegram_bot_id", unique=True)
    await database.bindings.create_index("active")
    await database.links.create_index([("binding_id", 1), ("telegram_chat_id", 1)], unique=True)
    await database.sessions.create_index([("binding_id", 1), ("telegram_chat_id", 1)], unique=True)


async def get_db_session():
    yield database


def get_database() -> AsyncIOMotorDatabase:
    return database
