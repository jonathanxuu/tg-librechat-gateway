import json
import base64
from dataclasses import dataclass
from typing import Awaitable, Callable

import httpx

from app.core.config import get_settings


class LibreChatError(RuntimeError):
    pass


@dataclass(slots=True)
class LibreChatLoginResult:
    token: str
    user_id: str
    email: str


@dataclass(slots=True)
class LibreChatReply:
    conversation_id: str
    parent_message_id: str
    text: str
    raw_final_event: dict


class LibreChatClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.default_headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        }

    async def login(self, base_url: str, email: str, password: str) -> LibreChatLoginResult:
        async with httpx.AsyncClient(
            timeout=self.settings.librechat_request_timeout_seconds,
            headers=self.default_headers,
        ) as client:
            response = await client.post(
                f"{base_url.rstrip('/')}/api/auth/login",
                json={"email": email, "password": password},
            )
        response.raise_for_status()
        data = response.json()
        token = data.get("token")
        user = data.get("user") or {}
        user_id = user.get("id")
        if not token or not user_id:
            raise LibreChatError("LibreChat login succeeded but token or user id is missing.")
        return LibreChatLoginResult(token=token, user_id=user_id, email=user.get("email", email))

    async def verify_token(self, base_url: str, token: str) -> LibreChatLoginResult:
        headers = {**self.default_headers, "Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(
            timeout=self.settings.librechat_request_timeout_seconds,
            headers=self.default_headers,
        ) as client:
            response = await client.get(f"{base_url.rstrip('/')}/api/models", headers=headers)
        response.raise_for_status()

        payload = self._decode_jwt_payload(token)
        user_id = payload.get("id") or payload.get("sub")
        if not isinstance(user_id, str) or not user_id:
            raise LibreChatError("LibreChat token is valid, but no user id was found in token payload.")

        email = payload.get("email")
        return LibreChatLoginResult(
            token=token,
            user_id=user_id,
            email=email if isinstance(email, str) else "",
        )

    async def send_message(
        self,
        *,
        base_url: str,
        token: str,
        text: str,
        endpoint: str,
        endpoint_type: str,
        model: str,
        agent_id: str | None,
        conversation_id: str | None,
        parent_message_id: str | None,
    ) -> LibreChatReply:
        payload: dict[str, object] = {
            "text": text,
            "conversationId": conversation_id or "new",
            "endpoint": endpoint,
            "endpointType": endpoint_type,
            "model": model,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        if parent_message_id:
            payload["parentMessageId"] = parent_message_id

        headers = {**self.default_headers, "Authorization": f"Bearer {token}"}
        chat_url = (
            f"{base_url.rstrip('/')}/api/agents/chat"
            if agent_id
            else f"{base_url.rstrip('/')}/api/agents/chat/{endpoint}"
        )
        async with httpx.AsyncClient(
            timeout=self.settings.librechat_request_timeout_seconds,
            headers=self.default_headers,
        ) as client:
            response = await client.post(chat_url, json=payload, headers=headers)
            response.raise_for_status()
            started = response.json()
            stream_id = started.get("streamId")
            if not stream_id:
                raise LibreChatError("LibreChat did not return a streamId.")

            final_event = await self._consume_final_event(client, base_url, token, stream_id)

        response_message = final_event.get("responseMessage") or {}
        conversation = final_event.get("conversation") or {}
        final_conversation_id = conversation.get("conversationId") or started.get("conversationId")
        final_parent_message_id = response_message.get("messageId")
        text_content = self._extract_text(response_message)

        if not final_conversation_id or not final_parent_message_id:
            raise LibreChatError("LibreChat final event did not include conversation or message ids.")

        return LibreChatReply(
            conversation_id=final_conversation_id,
            parent_message_id=final_parent_message_id,
            text=text_content,
            raw_final_event=final_event,
        )

    async def stream_message(
        self,
        *,
        base_url: str,
        token: str,
        text: str,
        endpoint: str,
        endpoint_type: str,
        model: str,
        agent_id: str | None,
        conversation_id: str | None,
        parent_message_id: str | None,
        on_text_delta: Callable[[str], Awaitable[None]] | None = None,
    ) -> LibreChatReply:
        payload: dict[str, object] = {
            "text": text,
            "conversationId": conversation_id or "new",
            "endpoint": endpoint,
            "endpointType": endpoint_type,
            "model": model,
        }
        if agent_id:
            payload["agent_id"] = agent_id
        if parent_message_id:
            payload["parentMessageId"] = parent_message_id

        headers = {**self.default_headers, "Authorization": f"Bearer {token}"}
        chat_url = (
            f"{base_url.rstrip('/')}/api/agents/chat"
            if agent_id
            else f"{base_url.rstrip('/')}/api/agents/chat/{endpoint}"
        )
        async with httpx.AsyncClient(
            timeout=self.settings.librechat_request_timeout_seconds,
            headers=self.default_headers,
        ) as client:
            response = await client.post(chat_url, json=payload, headers=headers)
            response.raise_for_status()
            started = response.json()
            stream_id = started.get("streamId")
            if not stream_id:
                raise LibreChatError("LibreChat did not return a streamId.")

            final_event = await self._consume_stream(
                client,
                base_url,
                token,
                stream_id,
                on_text_delta=on_text_delta,
            )

        response_message = final_event.get("responseMessage") or {}
        conversation = final_event.get("conversation") or {}
        final_conversation_id = conversation.get("conversationId") or started.get("conversationId")
        final_parent_message_id = response_message.get("messageId")
        text_content = self._extract_text(response_message)

        if not final_conversation_id or not final_parent_message_id:
            raise LibreChatError("LibreChat final event did not include conversation or message ids.")

        return LibreChatReply(
            conversation_id=final_conversation_id,
            parent_message_id=final_parent_message_id,
            text=text_content,
            raw_final_event=final_event,
        )

    async def _consume_final_event(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        token: str,
        stream_id: str,
    ) -> dict:
        final_event = await self._consume_stream(client, base_url, token, stream_id)
        return final_event

    async def _consume_stream(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        token: str,
        stream_id: str,
        on_text_delta: Callable[[str], Awaitable[None]] | None = None,
    ) -> dict:
        headers = {"Authorization": f"Bearer {token}"}
        async with client.stream(
            "GET",
            f"{base_url.rstrip('/')}/api/agents/chat/stream/{stream_id}",
            headers=headers,
            timeout=self.settings.telegram_reply_timeout_seconds,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = json.loads(line[6:])
                if on_text_delta is not None:
                    delta_text = self._extract_delta_text(data)
                    if delta_text:
                        await on_text_delta(delta_text)
                if data.get("final") is True:
                    return data
        raise LibreChatError("LibreChat stream ended before a final event was received.")

    def _extract_delta_text(self, event: dict) -> str:
        payload = event.get("data") if isinstance(event.get("data"), dict) else event
        if not isinstance(payload, dict):
            return ""

        delta = payload.get("delta")
        if not isinstance(delta, dict):
            return ""

        content = delta.get("content")
        if not isinstance(content, list):
            return ""

        parts: list[str] = []
        for item in content:
            if not isinstance(item, dict):
                continue
            text = item.get("text")
            if isinstance(text, str) and text:
                parts.append(text)
                continue
            if isinstance(text, dict):
                value = text.get("value")
                if isinstance(value, str) and value:
                    parts.append(value)
                    continue
            think = item.get("think")
            if isinstance(think, str) and think:
                parts.append(think)
        return "".join(parts)

    def _extract_text(self, response_message: dict) -> str:
        content = response_message.get("content")
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str) and text.strip():
                        return text
        text = response_message.get("text")
        if isinstance(text, str) and text.strip():
            return text
        return "(LibreChat returned an empty text response.)"

    def _decode_jwt_payload(self, token: str) -> dict:
        try:
            parts = token.split(".")
            if len(parts) < 2:
                raise ValueError("JWT must have at least two segments.")
            padded = parts[1] + "=" * (-len(parts[1]) % 4)
            payload = base64.urlsafe_b64decode(padded.encode("utf-8"))
            decoded = json.loads(payload.decode("utf-8"))
            if not isinstance(decoded, dict):
                raise ValueError("JWT payload is not an object.")
            return decoded
        except Exception as exc:  # noqa: BLE001
            raise LibreChatError("Unable to decode LibreChat token payload.") from exc

    async def list_models(self, base_url: str, token: str) -> dict:
        headers = {**self.default_headers, "Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(
            timeout=self.settings.librechat_request_timeout_seconds,
            headers=self.default_headers,
        ) as client:
            response = await client.get(f"{base_url.rstrip('/')}/api/models", headers=headers)
        response.raise_for_status()
        return response.json()
