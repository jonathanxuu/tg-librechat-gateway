import secrets
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status

from app.api.deps import get_gateway_service
from app.schemas.bindings import (
    BindingCreate,
    BindingCreateView,
    BindingSecretView,
    BindingUpdate,
    BindingView,
    GatewayLoginRequest,
    GatewaySessionView,
    WebBindingCreate,
)
from app.schemas.sessions import SessionView, TelegramLinkView
from app.services.gateway import DuplicateBindingError, GatewayService
from app.services.librechat import LibreChatClient


router = APIRouter(prefix="/api/v1")
SESSION_COOKIE = "gateway_session"


def _get_web_session(request: Request):
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        return None
    return request.app.state.web_auth_sessions.get(session_id)


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="删除绑定需要提供 Authorization: Bearer <librechat_token>。",
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Authorization 头格式不正确，请使用 Bearer <librechat_token>。",
        )
    return token.strip()


def _to_binding_view(binding) -> BindingView:
    return BindingView(
        id=binding.id,
        name=binding.name,
        librechat_base_url=binding.librechat_base_url,
        librechat_user_id=binding.librechat_user_id,
        librechat_email=binding.librechat_email,
        telegram_bot_id=binding.telegram_bot_id,
        telegram_bot_username=binding.telegram_bot_username,
        endpoint=binding.endpoint,
        endpoint_type=binding.endpoint_type,
        model=binding.model,
        agent_id=binding.agent_id,
        active=binding.active,
        last_update_id=binding.last_update_id,
        created_at=binding.created_at,
        updated_at=binding.updated_at,
    )


@router.get("/health", summary="健康检查", description="用于本地探活。")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post(
    "/session/login",
    response_model=GatewaySessionView,
    summary="登录 Gateway 会话",
    description="供绑定页面使用。使用 LibreChat 邮箱和密码换取一个临时的 gateway 会话 cookie。",
)
async def session_login(request: Request, response: Response, payload: GatewayLoginRequest) -> GatewaySessionView:
    librechat = LibreChatClient()
    login = await librechat.login(
        str(payload.librechat_base_url),
        payload.librechat_email,
        payload.librechat_password,
    )
    session_id = secrets.token_urlsafe(24)
    request.app.state.web_auth_sessions[session_id] = {
        "librechat_base_url": str(payload.librechat_base_url).rstrip("/"),
        "librechat_email": payload.librechat_email,
        "librechat_user_id": login.user_id,
        "token": login.token,
    }
    response.set_cookie(
        SESSION_COOKIE,
        session_id,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=60 * 60 * 8,
    )
    return GatewaySessionView(
        librechat_base_url=str(payload.librechat_base_url).rstrip("/"),
        librechat_email=payload.librechat_email,
        librechat_user_id=login.user_id,
    )


@router.post(
    "/session/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="退出 Gateway 会话",
)
async def session_logout(request: Request, response: Response) -> None:
    session_id = request.cookies.get(SESSION_COOKIE)
    if session_id:
        request.app.state.web_auth_sessions.pop(session_id, None)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/session/me", response_model=GatewaySessionView, summary="查看当前 Gateway 会话")
async def session_me(request: Request) -> GatewaySessionView:
    session = _get_web_session(request)
    if session is None:
        raise HTTPException(status_code=401, detail="Gateway 尚未登录 LibreChat。")
    return GatewaySessionView(
        librechat_base_url=session["librechat_base_url"],
        librechat_email=session["librechat_email"],
        librechat_user_id=session["librechat_user_id"],
    )


@router.get(
    "/session/models",
    summary="列出当前会话可见模型",
    description="供绑定页面下拉模型使用。",
)
async def session_models(request: Request) -> dict:
    session = _get_web_session(request)
    if session is None:
        raise HTTPException(status_code=401, detail="Gateway 尚未登录 LibreChat。")
    librechat = LibreChatClient()
    models = await librechat.list_models(session["librechat_base_url"], session["token"])
    return {
        "default_model": "openrouter/auto",
        "models": models,
    }


@router.post(
    "/session/bindings",
    response_model=BindingCreateView,
    status_code=status.HTTP_201_CREATED,
    summary="通过 Gateway 会话创建绑定",
    description="供绑定页面使用。先登录 gateway，再只提交 bot token、模型和 agent。",
)
async def create_binding_from_session(
    payload: WebBindingCreate,
    request: Request,
    gateway: GatewayService = Depends(get_gateway_service),
) -> BindingCreateView:
    session = _get_web_session(request)
    if session is None:
        raise HTTPException(status_code=401, detail="请先通过 gateway 登录 LibreChat。")
    endpoint = "agents" if payload.agent_id else "OpenRouter"
    endpoint_type = "agents" if payload.agent_id else "custom"
    create_payload = BindingCreate(
        name=payload.name or f"Telegram Bot {payload.model}",
        librechat_base_url=session["librechat_base_url"],
        librechat_email=session["librechat_email"],
        librechat_token=session["token"],
        telegram_bot_token=payload.telegram_bot_token,
        endpoint=endpoint,
        endpoint_type=endpoint_type,
        model=payload.model,
        agent_id=payload.agent_id,
        active=payload.active,
    )
    try:
        binding, _unused = await gateway.create_binding(create_payload)
    except DuplicateBindingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await request.app.state.pollers.sync_binding(binding.id)
    return BindingCreateView(
        binding_id=binding.id,
        librechat_user_id=binding.librechat_user_id,
        message="绑定保存成功。现在去 Telegram 给这个 bot 发任意一句话，就会自动完成绑定。",
    )


@router.post(
    "/bindings",
    response_model=BindingCreateView,
    status_code=status.HTTP_201_CREATED,
    summary="创建绑定（第三方调用）",
    description=(
        "推荐给第三方服务调用的机器接口。"
        " 使用 librechat_token 而不是 LibreChat 密码。"
        " 创建后，Telegram 用户给 bot 发任意一句话即可自动加入这条 binding。"
    ),
)
async def create_binding(
    payload: BindingCreate,
    request: Request,
    gateway: GatewayService = Depends(get_gateway_service),
) -> BindingCreateView:
    try:
        binding, _unused = await gateway.create_binding(payload)
    except DuplicateBindingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await request.app.state.pollers.sync_binding(binding.id)
    return BindingCreateView(
        binding_id=binding.id,
        librechat_user_id=binding.librechat_user_id,
        message="绑定保存成功。现在去 Telegram 给这个 bot 发任意一句话，就会自动完成绑定。",
    )


@router.get("/bindings", response_model=list[BindingView], summary="列出全部绑定")
async def list_bindings(gateway: GatewayService = Depends(get_gateway_service)) -> list[BindingView]:
    bindings = await gateway.bindings.list_all()
    return [_to_binding_view(binding) for binding in bindings]


@router.get("/bindings/{binding_id}", response_model=BindingView, summary="查询单个绑定")
async def get_binding(binding_id: str, gateway: GatewayService = Depends(get_gateway_service)) -> BindingView:
    binding = await gateway.bindings.get(binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    return _to_binding_view(binding)


@router.get(
    "/bindings/{binding_id}/config",
    response_model=BindingSecretView,
    summary="查询脱敏配置",
)
async def get_binding_config(
    binding_id: str, gateway: GatewayService = Depends(get_gateway_service)
) -> BindingSecretView:
    binding = await gateway.bindings.get(binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    return BindingSecretView(**await gateway.get_masked_config(binding))


@router.patch(
    "/bindings/{binding_id}",
    response_model=BindingView,
    summary="更新绑定",
    description="可更新模型、agent_id、token、bot token 等字段。",
)
async def update_binding(
    binding_id: str,
    payload: BindingUpdate,
    request: Request,
    gateway: GatewayService = Depends(get_gateway_service),
) -> BindingView:
    binding = await gateway.bindings.get(binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    try:
        updated = await gateway.update_binding(binding, payload)
    except DuplicateBindingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await request.app.state.pollers.sync_binding(updated.id)
    return _to_binding_view(updated)


@router.delete(
    "/bindings/{binding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除绑定",
    description=(
        "会同时删除这条 binding 对应的 Telegram links 和 chat sessions。"
        " 必须提供这条 binding 所属 LibreChat 用户自己的 Bearer token。"
    ),
)
async def delete_binding(
    binding_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
    gateway: GatewayService = Depends(get_gateway_service),
) -> None:
    binding = await gateway.bindings.get(binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Binding not found")

    owner_verified = False
    if authorization:
        token = _extract_bearer_token(authorization)
        login = await LibreChatClient().verify_token(binding.librechat_base_url, token)
        if login.user_id != binding.librechat_user_id:
            raise HTTPException(status_code=403, detail="只有这条 binding 的所属用户本人才能删除。")
        owner_verified = True

    if not owner_verified:
        session = _get_web_session(request)
        if session and session.get("librechat_user_id") == binding.librechat_user_id:
            owner_verified = True

    if not owner_verified:
        raise HTTPException(
            status_code=401,
            detail="删除绑定需要提供本人 Authorization: Bearer <librechat_token>，或先在绑定页登录对应的 Gateway 会话。",
        )

    await gateway.delete_binding(binding)
    await request.app.state.pollers.stop(binding_id)


@router.get(
    "/bindings/{binding_id}/sessions",
    response_model=list[SessionView],
    summary="查询会话状态",
)
async def list_sessions(
    binding_id: str,
    gateway: GatewayService = Depends(get_gateway_service),
) -> list[SessionView]:
    binding = await gateway.bindings.get(binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    return [SessionView.model_validate(item) for item in await gateway.sessions.list_for_binding(binding_id)]


@router.get(
    "/bindings/{binding_id}/links",
    response_model=list[TelegramLinkView],
    summary="查询 Telegram 认领状态",
)
async def list_links(
    binding_id: str,
    gateway: GatewayService = Depends(get_gateway_service),
) -> list[TelegramLinkView]:
    binding = await gateway.bindings.get(binding_id)
    if binding is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    return [TelegramLinkView.model_validate(item) for item in await gateway.links.list_for_binding(binding_id)]


@router.get(
    "/users/{librechat_user_id}/bindings",
    response_model=list[BindingView],
    summary="按 LibreChat 用户查询绑定",
)
async def list_bindings_for_user(
    librechat_user_id: str,
    gateway: GatewayService = Depends(get_gateway_service),
) -> list[BindingView]:
    bindings = await gateway.bindings.get_by_user_id(librechat_user_id)
    return [_to_binding_view(binding) for binding in bindings]
