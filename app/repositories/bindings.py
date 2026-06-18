from datetime import datetime

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from app.models.binding import Binding


class BindingRepository:
    def __init__(self, database: AsyncIOMotorDatabase) -> None:
        self.collection = database.bindings

    async def create(self, binding: Binding) -> Binding:
        try:
            await self.collection.insert_one(binding.model_dump())
        except DuplicateKeyError:
            raise
        return binding

    async def list_all(self) -> list[Binding]:
        docs = await self.collection.find({}, {"_id": 0}).sort("created_at", DESCENDING).to_list(length=None)
        return [Binding.model_validate(doc) for doc in docs]

    async def list_active(self) -> list[Binding]:
        docs = (
            await self.collection.find({"active": True}, {"_id": 0})
            .sort("created_at", ASCENDING)
            .to_list(length=None)
        )
        return [Binding.model_validate(doc) for doc in docs]

    async def get(self, binding_id: str) -> Binding | None:
        doc = await self.collection.find_one({"id": binding_id}, {"_id": 0})
        return Binding.model_validate(doc) if doc else None

    async def get_by_user_id(self, librechat_user_id: str) -> list[Binding]:
        docs = await self.collection.find({"librechat_user_id": librechat_user_id}, {"_id": 0}).to_list(length=None)
        return [Binding.model_validate(doc) for doc in docs]

    async def get_one_by_user_id(self, librechat_user_id: str) -> Binding | None:
        doc = await self.collection.find_one({"librechat_user_id": librechat_user_id}, {"_id": 0})
        return Binding.model_validate(doc) if doc else None

    async def get_by_bot_id(self, telegram_bot_id: int) -> Binding | None:
        doc = await self.collection.find_one({"telegram_bot_id": telegram_bot_id}, {"_id": 0})
        return Binding.model_validate(doc) if doc else None

    async def update(self, binding: Binding) -> Binding:
        binding.updated_at = datetime.utcnow()
        try:
            await self.collection.replace_one({"id": binding.id}, binding.model_dump(), upsert=False)
        except DuplicateKeyError:
            raise
        return binding

    async def delete(self, binding: Binding) -> None:
        await self.collection.delete_one({"id": binding.id})
