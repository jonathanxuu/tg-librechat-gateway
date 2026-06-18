from datetime import datetime

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from app.models.session import ChatSession


class SessionRepository:
    def __init__(self, database: AsyncIOMotorDatabase) -> None:
        self.collection = database.sessions

    async def list_for_binding(self, binding_id: str) -> list[ChatSession]:
        docs = (
            await self.collection.find({"binding_id": binding_id}, {"_id": 0})
            .sort("updated_at", DESCENDING)
            .to_list(length=None)
        )
        return [ChatSession.model_validate(doc) for doc in docs]

    async def get_for_chat(self, binding_id: str, telegram_chat_id: int) -> ChatSession | None:
        doc = await self.collection.find_one(
            {"binding_id": binding_id, "telegram_chat_id": telegram_chat_id},
            {"_id": 0},
        )
        return ChatSession.model_validate(doc) if doc else None

    async def upsert_for_chat(
        self,
        binding_id: str,
        telegram_chat_id: int,
        conversation_id: str | None,
        parent_message_id: str | None,
        last_user_text: str | None,
    ) -> ChatSession:
        existing = await self.get_for_chat(binding_id, telegram_chat_id)
        if existing is None:
            session = ChatSession(
                binding_id=binding_id,
                telegram_chat_id=telegram_chat_id,
                conversation_id=conversation_id,
                parent_message_id=parent_message_id,
                last_user_text=last_user_text,
            )
            try:
                await self.collection.insert_one(session.model_dump())
            except DuplicateKeyError:
                return await self.get_for_chat(binding_id, telegram_chat_id)
            return session

        existing.conversation_id = conversation_id
        existing.parent_message_id = parent_message_id
        existing.last_user_text = last_user_text
        existing.updated_at = datetime.utcnow()
        await self.collection.replace_one(
            {"binding_id": binding_id, "telegram_chat_id": telegram_chat_id},
            existing.model_dump(),
        )
        return existing

    async def reset_for_chat(self, binding_id: str, telegram_chat_id: int) -> ChatSession:
        existing = await self.get_for_chat(binding_id, telegram_chat_id)
        if existing is None:
            session = ChatSession(binding_id=binding_id, telegram_chat_id=telegram_chat_id)
            try:
                await self.collection.insert_one(session.model_dump())
            except DuplicateKeyError:
                return await self.get_for_chat(binding_id, telegram_chat_id)
            return session

        existing.conversation_id = None
        existing.parent_message_id = None
        existing.last_user_text = None
        existing.updated_at = datetime.utcnow()
        await self.collection.replace_one(
            {"binding_id": binding_id, "telegram_chat_id": telegram_chat_id},
            existing.model_dump(),
        )
        return existing

    async def delete_for_binding(self, binding_id: str) -> None:
        await self.collection.delete_many({"binding_id": binding_id})
