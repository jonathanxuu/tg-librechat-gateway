from fastapi import Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.session import get_db_session
from app.services.crypto import CryptoService
from app.services.gateway import GatewayService
from app.services.librechat import LibreChatClient
from app.services.telegram import TelegramClient


def get_crypto_service() -> CryptoService:
    return CryptoService()


def get_librechat_client() -> LibreChatClient:
    return LibreChatClient()


def get_telegram_client() -> TelegramClient:
    return TelegramClient()


async def get_gateway_service(
    session: AsyncIOMotorDatabase = Depends(get_db_session),
) -> GatewayService:
    return GatewayService(
        session=session,
        crypto=CryptoService(),
        librechat=LibreChatClient(),
        telegram=TelegramClient(),
    )
