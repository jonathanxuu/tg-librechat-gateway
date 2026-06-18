from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_database, init_db
from app.services.crypto import CryptoService
from app.services.gateway import PollerManager
from app.services.librechat import LibreChatClient
from app.services.telegram import TelegramClient
from app.web.views import router as web_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    await init_db()
    app.state.pollers = PollerManager(
        session_factory=get_database,
        crypto=CryptoService(),
        librechat=LibreChatClient(),
        telegram=TelegramClient(),
    )
    app.state.web_auth_sessions = {}
    await app.state.pollers.load_active_bindings()
    yield
    await app.state.pollers.shutdown()


app = FastAPI(
    title="LibreChat Telegram Gateway",
    version="0.1.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(web_router)
app.include_router(router)
