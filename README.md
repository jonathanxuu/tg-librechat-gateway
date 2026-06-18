# LibreChat Telegram Gateway

一个独立的、本地优先的 Telegram Gateway。

它不修改 LibreChat 代码，而是通过 LibreChat 已有公开接口完成：

- 用户绑定自己的 Telegram Bot Token
- 绑定到某个 LibreChat 用户
- Telegram 消息转发到 LibreChat
- 保存 `conversationId` / `parentMessageId`
- 让 Telegram 和 LibreChat Web 共享同一个用户上下文与对话记忆

## 设计目标

- 独立仓库，独立服务
- 本地模式优先，不依赖云服务
- 持久化使用本地 MongoDB
- 产品化模块划分
- 每个用户都有独立配置查询接口
- 不侵入 LibreChat 主仓库

## 当前能力

- `POST /api/v1/bindings` 创建绑定
- `GET /api/v1/bindings` 列出绑定
- `GET /api/v1/bindings/{binding_id}` 查询绑定详情
- `PATCH /api/v1/bindings/{binding_id}` 更新配置
- `DELETE /api/v1/bindings/{binding_id}` 删除绑定
- `GET /api/v1/bindings/{binding_id}/config` 查询当前脱敏配置
- `GET /api/v1/bindings/{binding_id}/links` 查询当前 Telegram chats
- `GET /api/v1/bindings/{binding_id}/sessions` 查询 Telegram 会话
- `GET /api/v1/users/{librechat_user_id}/bindings` 按 LibreChat 用户查询
- 多 bot 长轮询
- Telegram 首次私聊自动绑定
- `/new` 重置 Telegram 对话上下文
- `/status` 查看当前映射的 LibreChat conversation

## 本地运行

```bash
cd /Users/xyz/Documents/github/librechat-telegram-gateway
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8091 --reload
```

默认会连接：

- `mongodb://127.0.0.1:27017/librechat_telegram_gateway`

启动后打开：

- 绑定页面: [http://127.0.0.1:8091/](http://127.0.0.1:8091/)
- Swagger UI: [http://127.0.0.1:8091/docs](http://127.0.0.1:8091/docs)

## 创建绑定

你需要准备：

- `librechat_base_url`，例如 `http://127.0.0.1:3081`
- 一个已经从 LibreChat `POST /api/auth/login` 拿到的 `token`
- Telegram Bot Token
- 目标 endpoint / model

建议本地先用你已经跑通的 OpenRouter 配置，例如：

```json
{
  "name": "xyz-local-bot",
  "librechat_base_url": "http://127.0.0.1:3081",
  "librechat_token": "eyJhbGciOi...",
  "telegram_bot_token": "123456:ABC...",
  "endpoint": "OpenRouter",
  "endpoint_type": "custom",
  "model": "openrouter/auto"
}
```

创建成功后，接口会返回 `binding_id` 和一条提示文案。
保存成功后，直接去 Telegram 给你的 bot 发任意一句话，当前私聊 chat 就会自动加入这条 binding。

如果你先发 `/start` 也可以，gateway 会把它当作自动绑定入口来处理，不再需要额外的 code。

## 会话连续性

Gateway 为每个 `binding + telegram_chat_id` 保存：

- `conversation_id`
- `parent_message_id`

这样同一个 bot 可以同时服务多个 Telegram 私聊 chat，并且每个 chat 都会继续接到各自独立的 LibreChat conversation 上。
由于底层仍是同一个 LibreChat 用户，因此你在 Web 里也能看到这些对话历史。

## 架构

```text
Telegram User
-> Telegram Bot API
-> Telegram Gateway
-> LibreChat Public Auth API
-> LibreChat Public Agents Chat API
-> LibreChat SSE Stream
-> Telegram Gateway
-> Telegram Bot API
```

主要模块：

- `app/api` HTTP 接口
- `app/models` 数据模型
- `app/repositories` 数据访问层
- `app/services/librechat.py` LibreChat 客户端
- `app/services/telegram.py` Telegram 客户端
- `app/services/gateway.py` 绑定与转发核心逻辑
- `app/services/poller.py` 多 bot 长轮询管理
