from dataclasses import dataclass

import httpx

from app.core.config import get_settings


class TelegramError(RuntimeError):
    pass


@dataclass(slots=True)
class TelegramBotInfo:
    bot_id: int
    username: str | None


@dataclass(slots=True)
class TelegramSentMessage:
    message_id: int


class TelegramClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _base_url(self, token: str) -> str:
        return f"https://api.telegram.org/bot{token}"

    async def get_me(self, token: str) -> TelegramBotInfo:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(f"{self._base_url(token)}/getMe")
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise TelegramError(payload.get("description", "Telegram getMe failed."))
        result = payload.get("result") or {}
        return TelegramBotInfo(bot_id=result["id"], username=result.get("username"))

    async def get_updates(self, token: str, offset: int | None, timeout: int) -> list[dict]:
        params = {"timeout": timeout}
        if offset is not None:
            params["offset"] = offset
        async with httpx.AsyncClient(timeout=timeout + 10) as client:
            response = await client.get(f"{self._base_url(token)}/getUpdates", params=params)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise TelegramError(payload.get("description", "Telegram getUpdates failed."))
        return list(payload.get("result") or [])

    async def send_message(self, token: str, chat_id: int, text: str) -> TelegramSentMessage:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self._base_url(token)}/sendMessage",
                json={"chat_id": chat_id, "text": self._normalize_text(text)},
            )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise TelegramError(payload.get("description", "Telegram sendMessage failed."))
        result = payload.get("result") or {}
        return TelegramSentMessage(message_id=result["message_id"])

    async def send_chat_action(self, token: str, chat_id: int, action: str = "typing") -> None:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self._base_url(token)}/sendChatAction",
                json={"chat_id": chat_id, "action": action},
            )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise TelegramError(payload.get("description", "Telegram sendChatAction failed."))

    async def edit_message(self, token: str, chat_id: int, message_id: int, text: str) -> None:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self._base_url(token)}/editMessageText",
                json={
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "text": self._normalize_text(text),
                },
            )
        response.raise_for_status()
        payload = response.json()
        if payload.get("ok"):
            return

        description = payload.get("description", "Telegram editMessageText failed.")
        if "message is not modified" in description.lower():
            return
        raise TelegramError(description)

    def _normalize_text(self, text: str) -> str:
        normalized = text or ""
        if len(normalized) <= 4096:
            return normalized
        return normalized[:4093] + "..."
