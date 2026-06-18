import contextlib
import asyncio
import logging
import time
from pymongo.errors import DuplicateKeyError
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.binding import Binding
from app.models.link import TelegramLink
from app.repositories.bindings import BindingRepository
from app.repositories.links import LinkRepository
from app.repositories.sessions import SessionRepository
from app.schemas.bindings import BindingCreate, BindingUpdate
from app.services.crypto import CryptoService
from app.services.librechat import LibreChatClient
from app.services.telegram import TelegramClient
from app.utils.mask import mask_email, mask_secret


logger = logging.getLogger(__name__)


class DuplicateBindingError(ValueError):
    pass


class GatewayService:
    def __init__(
        self,
        session: AsyncIOMotorDatabase,
        crypto: CryptoService,
        librechat: LibreChatClient,
        telegram: TelegramClient,
    ) -> None:
        self.session = session
        self.crypto = crypto
        self.librechat = librechat
        self.telegram = telegram
        self.bindings = BindingRepository(session)
        self.links = LinkRepository(session)
        self.sessions = SessionRepository(session)

    async def create_binding(self, payload: BindingCreate) -> tuple[Binding, str]:
        login = await self.librechat.verify_token(str(payload.librechat_base_url), payload.librechat_token)
        bot = await self.telegram.get_me(payload.telegram_bot_token)
        existing_user_binding = await self.bindings.get_one_by_user_id(login.user_id)
        if existing_user_binding is not None:
            raise DuplicateBindingError("这个 LibreChat 用户已经绑定过一个 bot。一个用户只能绑定一个 bot。")

        existing_bot_binding = await self.bindings.get_by_bot_id(bot.bot_id)
        if existing_bot_binding is not None:
            raise DuplicateBindingError("这个 Telegram bot 已经绑定到其他用户。一个 bot 不能绑定多个用户。")

        binding = Binding(
            name=payload.name,
            librechat_base_url=str(payload.librechat_base_url).rstrip("/"),
            librechat_user_id=login.user_id,
            librechat_email=payload.librechat_email or login.email or "",
            librechat_token_encrypted=self.crypto.encrypt(payload.librechat_token),
            telegram_bot_token_encrypted=self.crypto.encrypt(payload.telegram_bot_token),
            telegram_bot_id=bot.bot_id,
            telegram_bot_username=bot.username,
            endpoint=payload.endpoint,
            endpoint_type=payload.endpoint_type,
            model=payload.model,
            agent_id=getattr(payload, "agent_id", None),
            active=payload.active,
        )
        try:
            created = await self.bindings.create(binding)
        except DuplicateKeyError as exc:
            raise DuplicateBindingError("绑定创建失败：当前用户或当前 bot 已经存在绑定。") from exc
        return created, ""

    async def update_binding(self, binding: Binding, payload: BindingUpdate) -> Binding:
        if payload.name is not None:
            binding.name = payload.name
        if payload.librechat_base_url is not None:
            binding.librechat_base_url = str(payload.librechat_base_url).rstrip("/")
        if payload.librechat_email is not None:
            binding.librechat_email = payload.librechat_email
        if payload.librechat_token is not None:
            binding.librechat_token_encrypted = self.crypto.encrypt(payload.librechat_token)
        if payload.telegram_bot_token is not None:
            bot = await self.telegram.get_me(payload.telegram_bot_token)
            existing_bot_binding = await self.bindings.get_by_bot_id(bot.bot_id)
            if existing_bot_binding is not None and existing_bot_binding.id != binding.id:
                raise DuplicateBindingError(
                    "这个 Telegram bot 已经绑定到其他用户。一个 bot 不能绑定多个用户。"
                )
            binding.telegram_bot_token_encrypted = self.crypto.encrypt(payload.telegram_bot_token)
            binding.telegram_bot_id = bot.bot_id
            binding.telegram_bot_username = bot.username
        if payload.endpoint is not None:
            binding.endpoint = payload.endpoint
        if payload.endpoint_type is not None:
            binding.endpoint_type = payload.endpoint_type
        if payload.model is not None:
            binding.model = payload.model
        if payload.agent_id is not None:
            binding.agent_id = payload.agent_id
        if payload.active is not None:
            binding.active = payload.active

        if payload.librechat_email or payload.librechat_token or payload.librechat_base_url:
            if not binding.librechat_token_encrypted:
                raise ValueError("当前 binding 没有可用的 LibreChat token，请重新创建或更新绑定。")
            token = self.crypto.decrypt(binding.librechat_token_encrypted)
            login = await self.librechat.verify_token(binding.librechat_base_url, token)
            existing_user_binding = await self.bindings.get_one_by_user_id(login.user_id)
            if existing_user_binding is not None and existing_user_binding.id != binding.id:
                raise DuplicateBindingError(
                    "这个 LibreChat 用户已经绑定过一个 bot。一个用户只能绑定一个 bot。"
                )
            binding.librechat_user_id = login.user_id
            if not binding.librechat_email:
                binding.librechat_email = login.email or binding.librechat_email

        try:
            return await self.bindings.update(binding)
        except DuplicateKeyError as exc:
            raise DuplicateBindingError("绑定更新失败：当前用户或当前 bot 已经存在绑定。") from exc

    async def get_masked_config(self, binding: Binding) -> dict:
        bot_token = self.crypto.decrypt(binding.telegram_bot_token_encrypted)
        return {
            "binding_id": binding.id,
            "masked_telegram_bot_token": mask_secret(bot_token),
            "masked_librechat_email": mask_email(binding.librechat_email),
            "endpoint": binding.endpoint,
            "endpoint_type": binding.endpoint_type,
            "model": binding.model,
            "agent_id": binding.agent_id,
        }

    async def handle_update(self, binding: Binding, update: dict) -> None:
        message = update.get("message") or {}
        text = message.get("text")
        if not isinstance(text, str) or not text.strip():
            return
        chat = message.get("chat") or {}
        from_user = message.get("from") or {}
        if chat.get("type") != "private":
            await self._send_reply(
                binding,
                chat.get("id"),
                "目前只支持私聊 bot，不处理群聊消息。",
            )
            return

        chat_id = chat.get("id")
        if chat_id is None:
            return

        normalized = text.strip()
        if normalized.startswith("/start"):
            await self._handle_start(binding, chat_id, from_user)
            return

        link = await self.links.get_for_chat(binding.id, chat_id)
        if link is None:
            link = await self._auto_link_first_chat(binding, chat_id, from_user)

        if normalized == "/new":
            await self.sessions.reset_for_chat(binding.id, chat_id)
            await self._send_reply(
                binding,
                chat_id,
                "已重置当前 Telegram 会话。下一条消息会开启新的 LibreChat conversation。",
            )
            return

        if normalized == "/status":
            session = await self.sessions.get_for_chat(binding.id, chat_id)
            if session and session.conversation_id:
                await self._send_reply(
                    binding,
                    chat_id,
                    f"当前 conversationId: {session.conversation_id}\n当前 parentMessageId: {session.parent_message_id or '(none)'}",
                )
            else:
                await self._send_reply(binding, chat_id, "当前还没有已建立的 LibreChat 会话。")
            return

        await self._forward_message(binding, chat_id, normalized)

    async def _forward_message(self, binding: Binding, chat_id: int, text: str) -> None:
        if not binding.librechat_token_encrypted:
            raise ValueError("当前 binding 没有可用的 LibreChat token。")
        token = self.crypto.decrypt(binding.librechat_token_encrypted)
        bot_token = self.crypto.decrypt(binding.telegram_bot_token_encrypted)

        session = await self.sessions.get_for_chat(binding.id, chat_id)
        typing_stop = asyncio.Event()

        async def keep_typing() -> None:
            try:
                while not typing_stop.is_set():
                    await self.telegram.send_chat_action(bot_token, chat_id, "typing")
                    try:
                        await asyncio.wait_for(typing_stop.wait(), timeout=4.0)
                    except asyncio.TimeoutError:
                        continue
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.debug("Failed to send Telegram typing action", exc_info=True)

        typing_task = asyncio.create_task(keep_typing())
        placeholder = None
        streamed_text = ""
        last_sent_text = ""
        last_edit_at = 0.0

        async def on_text_delta(delta_text: str) -> None:
            nonlocal streamed_text, last_sent_text, last_edit_at, placeholder
            if not delta_text:
                return
            streamed_text += delta_text
            now = time.monotonic()
            if now - last_edit_at < 0.8 and len(streamed_text) - len(last_sent_text) < 80:
                return
            if streamed_text.strip() and streamed_text != last_sent_text:
                if placeholder is None:
                    placeholder = await self.telegram.send_message(bot_token, chat_id, streamed_text)
                else:
                    await self.telegram.edit_message(bot_token, chat_id, placeholder.message_id, streamed_text)
                last_sent_text = streamed_text
                last_edit_at = now

        try:
            reply = await self.librechat.stream_message(
                base_url=binding.librechat_base_url,
                token=token,
                text=text,
                endpoint=binding.endpoint,
                endpoint_type=binding.endpoint_type,
                model=binding.model,
                agent_id=binding.agent_id,
                conversation_id=session.conversation_id if session else None,
                parent_message_id=session.parent_message_id if session else None,
                on_text_delta=on_text_delta,
            )
            final_text = reply.text or streamed_text or "(LibreChat returned an empty text response.)"
            if placeholder is None:
                await self.telegram.send_message(bot_token, chat_id, final_text)
            elif final_text != last_sent_text:
                await self.telegram.edit_message(bot_token, chat_id, placeholder.message_id, final_text)
            await self.sessions.upsert_for_chat(
                binding.id,
                chat_id,
                reply.conversation_id,
                reply.parent_message_id,
                text,
            )
        finally:
            typing_stop.set()
            typing_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await typing_task

    async def _handle_start(
        self,
        binding: Binding,
        chat_id: int,
        from_user: dict,
    ) -> None:
        existing = await self.links.get_for_chat(binding.id, chat_id)
        if existing is None:
            await self._auto_link_first_chat(binding, chat_id, from_user)
            await self._send_reply(
                binding,
                chat_id,
                "欢迎，自动绑定已经完成。现在直接发消息就可以和 LibreChat 对话了。",
            )
            return

        await self._send_reply(
            binding,
            chat_id,
            "这个 Telegram chat 已经绑定好了。直接发消息就可以继续当前上下文。",
        )

    async def _auto_link_first_chat(
        self,
        binding: Binding,
        chat_id: int,
        from_user: dict,
    ) -> TelegramLink:
        existing = await self.links.get_for_chat(binding.id, chat_id)
        if existing is not None:
            return existing

        link = await self.links.create(
            TelegramLink(
                binding_id=binding.id,
                telegram_chat_id=chat_id,
                telegram_user_id=from_user.get("id") or 0,
                telegram_username=from_user.get("username"),
                telegram_first_name=from_user.get("first_name"),
                active=True,
            )
        )
        await self._send_reply(
            binding,
            chat_id,
            "已完成绑定。",
        )
        return link

    async def _send_reply(self, binding: Binding, chat_id: int | None, text: str) -> None:
        if chat_id is None:
            return
        await self.telegram.send_message(
            self.crypto.decrypt(binding.telegram_bot_token_encrypted),
            chat_id,
            text,
        )

    async def delete_binding(self, binding: Binding) -> None:
        await self.links.delete_for_binding(binding.id)
        await self.sessions.delete_for_binding(binding.id)
        await self.bindings.delete(binding)

class PollerManager:
    def __init__(
        self,
        session_factory,
        crypto: CryptoService,
        librechat: LibreChatClient,
        telegram: TelegramClient,
    ) -> None:
        self.session_factory = session_factory
        self.crypto = crypto
        self.librechat = librechat
        self.telegram = telegram
        self.tasks: dict[str, asyncio.Task] = {}
        self.settings = None

    async def sync_binding(self, binding_id: str) -> None:
        database = self.session_factory()
        bindings = BindingRepository(database)
        binding = await bindings.get(binding_id)
        if binding is None or not binding.active:
            await self.stop(binding_id)
            return
        await self.start(binding_id)

    async def load_active_bindings(self) -> None:
        bindings = await BindingRepository(self.session_factory()).list_active()
        for binding in bindings:
            await self.start(binding.id)

    async def start(self, binding_id: str) -> None:
        if binding_id in self.tasks and not self.tasks[binding_id].done():
            return
        task = asyncio.create_task(self._run(binding_id), name=f"telegram-poller:{binding_id}")
        self.tasks[binding_id] = task

    async def stop(self, binding_id: str) -> None:
        task = self.tasks.pop(binding_id, None)
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def shutdown(self) -> None:
        for binding_id in list(self.tasks.keys()):
            await self.stop(binding_id)

    async def _run(self, binding_id: str) -> None:
        from app.core.config import get_settings

        settings = get_settings()
        while True:
            try:
                gateway = GatewayService(self.session_factory(), self.crypto, self.librechat, self.telegram)
                binding = await gateway.bindings.get(binding_id)
                if binding is None or not binding.active:
                    return
                token = self.crypto.decrypt(binding.telegram_bot_token_encrypted)
                updates = await self.telegram.get_updates(
                    token,
                    None if binding.last_update_id is None else binding.last_update_id + 1,
                    settings.telegram_poll_timeout_seconds,
                )
                for update in updates:
                    current_binding = await gateway.bindings.get(binding_id)
                    if current_binding is None or not current_binding.active:
                        return
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        current_binding.last_update_id = update_id
                    await gateway.handle_update(current_binding, update)
                    await gateway.bindings.update(current_binding)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("Telegram poller failed for binding %s: %s", binding_id, exc)
                await asyncio.sleep(3)
