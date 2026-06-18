from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.link import TelegramLink


class LinkRepository:
    def __init__(self, database: AsyncIOMotorDatabase) -> None:
        self.collection = database.links

    async def create(self, link: TelegramLink) -> TelegramLink:
        await self.collection.insert_one(link.model_dump())
        return link

    async def list_for_binding(self, binding_id: str) -> list[TelegramLink]:
        docs = await self.collection.find({"binding_id": binding_id}, {"_id": 0}).to_list(length=None)
        return [TelegramLink.model_validate(doc) for doc in docs]

    async def get_for_chat(self, binding_id: str, telegram_chat_id: int) -> TelegramLink | None:
        doc = await self.collection.find_one(
            {"binding_id": binding_id, "telegram_chat_id": telegram_chat_id, "active": True},
            {"_id": 0},
        )
        return TelegramLink.model_validate(doc) if doc else None

    async def delete_for_binding(self, binding_id: str) -> None:
        await self.collection.delete_many({"binding_id": binding_id})
