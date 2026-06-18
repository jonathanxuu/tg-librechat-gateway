const loginForm = document.getElementById("loginForm");
const loginButton = document.getElementById("loginButton");
const loginMessage = document.getElementById("loginMessage");
const logoutButton = document.getElementById("logoutButton");
const sessionSummary = document.getElementById("sessionSummary");
const bindingPanel = document.getElementById("bindingPanel");
const bindingsPanel = document.getElementById("bindingsPanel");
const form = document.getElementById("bindingForm");
const submitButton = document.getElementById("submitButton");
const formMessage = document.getElementById("formMessage");
const bindingsList = document.getElementById("bindingsList");
const bindingsEmpty = document.getElementById("bindingsEmpty");
const refreshBindingsButton = document.getElementById("refreshBindings");
const bindingCardTemplate = document.getElementById("bindingCardTemplate");
const modelOptions = document.getElementById("modelOptions");

function showMessage(text, kind = "success") {
  formMessage.textContent = text;
  formMessage.className = `message ${kind}`;
  formMessage.classList.remove("hidden");
}

function showLoginMessage(text, kind = "success") {
  loginMessage.textContent = text;
  loginMessage.className = `message ${kind}`;
  loginMessage.classList.remove("hidden");
}

function clearLoginMessage() {
  loginMessage.textContent = "";
  loginMessage.className = "message hidden";
}

function clearMessage() {
  formMessage.textContent = "";
  formMessage.className = "message hidden";
}

function setLoggedInState(session) {
  const loggedIn = Boolean(session);
  bindingPanel.classList.toggle("hidden", !loggedIn);
  bindingsPanel.classList.toggle("hidden", !loggedIn);
  logoutButton.classList.toggle("hidden", !loggedIn);
  sessionSummary.classList.toggle("hidden", !loggedIn);

  if (loggedIn) {
    sessionSummary.textContent = `已登录：${session.librechat_email} · 用户 ID：${session.librechat_user_id} · 地址：${session.librechat_base_url}`;
  } else {
    sessionSummary.textContent = "";
  }
}

function flattenModelOptions(payload) {
  const models = payload?.models || {};
  const options = [{ endpoint: "OpenRouter", label: "OpenRouter / openrouter/auto", model: "openrouter/auto" }];
  for (const [endpoint, values] of Object.entries(models)) {
    if (!Array.isArray(values)) {
      continue;
    }
    for (const model of values.slice(0, 40)) {
      options.push({
        endpoint,
        label: `${endpoint} / ${model}`,
        model,
      });
    }
  }
  return options;
}

async function loadSession() {
  try {
    const session = await api("/api/v1/session/me");
    setLoggedInState(session);
    return session;
  } catch (_error) {
    setLoggedInState(null);
    return null;
  }
}

async function loadModels() {
  try {
    const payload = await api("/api/v1/session/models");
    const options = flattenModelOptions(payload);
    modelOptions.innerHTML = options
      .map((option) => `<option value="${escapeHtml(option.model)}" label="${escapeHtml(option.label)}"></option>`)
      .join("");
  } catch (_error) {
    modelOptions.innerHTML = `<option value="openrouter/auto" label="OpenRouter / openrouter/auto"></option>`;
  }
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderDetailList(container, items, emptyText = "暂无数据") {
  if (!items.length) {
    container.innerHTML = `<div class="detail-empty">${escapeHtml(emptyText)}</div>`;
    return;
  }

  container.innerHTML = items
    .map(
      ({ label, value, mono = false, long = false }) => `
        <dt>${escapeHtml(label)}</dt>
        <dd class="${mono ? "detail-mono" : ""} ${long ? "detail-value-long" : ""}">${value}</dd>
      `,
    )
    .join("");
}

function statusBadge(text, kind = "idle") {
  return `<span class="detail-badge ${kind}">${escapeHtml(text)}</span>`;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    let message = `请求失败（${response.status}）`;
    try {
      const payload = await response.json();
      message = payload.detail || payload.message || message;
    } catch (_error) {
      // ignore parsing failure
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return null;
  }
  return response.json();
}

function createBindingCard(binding) {
  const fragment = bindingCardTemplate.content.cloneNode(true);
  const card = fragment.querySelector(".binding-card");
  const name = fragment.querySelector(".binding-name");
  const meta = fragment.querySelector(".binding-meta");
  const active = fragment.querySelector(".binding-active");
  const details = fragment.querySelector(".binding-details");
  const loadDetailsButton = fragment.querySelector(".load-details");
  const deleteButton = fragment.querySelector(".delete-binding");
  const configOutput = fragment.querySelector(".config-output");
  const linksOutput = fragment.querySelector(".links-output");
  const sessionsOutput = fragment.querySelector(".sessions-output");

  name.textContent = binding.name;
  meta.textContent = `${binding.librechat_email} · ${binding.endpoint}/${binding.model}${binding.agent_id ? ` · agent ${binding.agent_id}` : ""} · bot @${binding.telegram_bot_username || "unknown"}`;
  active.textContent = binding.active ? "已启用" : "未启用";
  active.classList.add(binding.active ? "active" : "inactive");

  loadDetailsButton.addEventListener("click", async () => {
    const isVisible = !details.classList.contains("hidden");
    if (isVisible) {
      details.classList.add("hidden");
      loadDetailsButton.textContent = "查看详情";
      return;
    }

    loadDetailsButton.disabled = true;
    loadDetailsButton.textContent = "加载中...";

    try {
      const [config, links, sessions] = await Promise.all([
        api(`/api/v1/bindings/${binding.id}/config`),
        api(`/api/v1/bindings/${binding.id}/links`),
        api(`/api/v1/bindings/${binding.id}/sessions`),
      ]);
      const latestLink = links[0];
      const latestSession = sessions[0];

      renderDetailList(configOutput, [
        { label: "绑定 ID", value: escapeHtml(config.binding_id), mono: true },
        { label: "邮箱", value: escapeHtml(config.masked_librechat_email) },
        { label: "Bot Token", value: escapeHtml(config.masked_telegram_bot_token), mono: true },
        { label: "Endpoint", value: escapeHtml(config.endpoint) },
        { label: "类型", value: escapeHtml(config.endpoint_type) },
        { label: "模型", value: escapeHtml(config.model), mono: true },
        { label: "Agent ID", value: escapeHtml(config.agent_id || "(未设置)"), mono: true },
      ]);

      if (latestLink) {
        renderDetailList(linksOutput, [
          { label: "状态", value: statusBadge("已认领", "ok") },
          { label: "Chat ID", value: escapeHtml(latestLink.telegram_chat_id), mono: true },
          { label: "用户 ID", value: escapeHtml(latestLink.telegram_user_id), mono: true },
          { label: "用户名", value: escapeHtml(latestLink.telegram_username || "(无)") },
          { label: "显示名", value: escapeHtml(latestLink.telegram_first_name || "(无)") },
          { label: "认领时间", value: escapeHtml(latestLink.linked_at) },
        ]);
      } else {
        renderDetailList(linksOutput, [], "这个 bot 还没有被 Telegram chat 自动认领。");
      }

      if (latestSession) {
        renderDetailList(sessionsOutput, [
          { label: "状态", value: statusBadge("会话已建立", "ok") },
          { label: "Conversation", value: escapeHtml(latestSession.conversation_id || "(无)"), mono: true, long: true },
          { label: "Parent Msg", value: escapeHtml(latestSession.parent_message_id || "(无)"), mono: true, long: true },
          { label: "Telegram Chat", value: escapeHtml(latestSession.telegram_chat_id), mono: true },
          { label: "最近用户消息", value: escapeHtml(latestSession.last_user_text || "(无)"), long: true },
          { label: "更新时间", value: escapeHtml(latestSession.updated_at) },
        ]);
      } else {
        renderDetailList(sessionsOutput, [], "还没有生成 Telegram 会话。");
      }

      details.classList.remove("hidden");
      loadDetailsButton.textContent = "收起详情";
    } catch (error) {
      showMessage(error.message, "error");
      loadDetailsButton.textContent = "查看详情";
    } finally {
      loadDetailsButton.disabled = false;
    }
  });

  deleteButton.addEventListener("click", async () => {
    const confirmed = window.confirm(`确定要删除「${binding.name}」吗？这会删除 bot 配置、认领关系和会话状态。`);
    if (!confirmed) {
      return;
    }

    deleteButton.disabled = true;
    try {
      await api(`/api/v1/bindings/${binding.id}`, {
        method: "DELETE",
      });
      showMessage("绑定已删除。");
      await loadBindings();
    } catch (error) {
      showMessage(error.message, "error");
    } finally {
      deleteButton.disabled = false;
    }
  });

  return card;
}

async function loadBindings() {
  const bindings = await api("/api/v1/bindings");
  bindingsList.innerHTML = "";

  if (!bindings.length) {
    bindingsEmpty.classList.remove("hidden");
    return;
  }

  bindingsEmpty.classList.add("hidden");
  bindings.forEach((binding) => {
    bindingsList.appendChild(createBindingCard(binding));
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearMessage();
  submitButton.disabled = true;
  submitButton.textContent = "保存中...";

  const formData = new FormData(form);
  const payload = {
    name: formData.get("name"),
    telegram_bot_token: formData.get("telegram_bot_token"),
    model: formData.get("model"),
    agent_id: formData.get("agent_id") || null,
    active: formData.get("active") === "on",
  };

  try {
    await api("/api/v1/session/bindings", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showMessage("绑定保存成功。现在去 Telegram 给这个 bot 发任意一句话，就会自动完成绑定。");
    form.reset();
    form.elements.model.value = "openrouter/auto";
    form.elements.agent_id.value = "";
    form.elements.active.checked = true;
    await loadBindings();
  } catch (error) {
    showMessage(error.message, "error");
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "保存绑定";
  }
});

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearLoginMessage();
  loginButton.disabled = true;
  loginButton.textContent = "登录中...";

  const formData = new FormData(loginForm);
  const payload = {
    librechat_base_url: formData.get("librechat_base_url"),
    librechat_email: formData.get("librechat_email"),
    librechat_password: formData.get("librechat_password"),
  };

  try {
    const session = await api("/api/v1/session/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setLoggedInState(session);
    showLoginMessage("Gateway 登录成功。现在下面的绑定表单只需要填 bot token、模型和 agent。");
    await loadModels();
    await loadBindings();
  } catch (error) {
    showLoginMessage(error.message, "error");
  } finally {
    loginButton.disabled = false;
    loginButton.textContent = "登录 Gateway";
  }
});

logoutButton.addEventListener("click", async () => {
  clearLoginMessage();
  await api("/api/v1/session/logout", { method: "POST" });
  setLoggedInState(null);
});

refreshBindingsButton.addEventListener("click", async () => {
  clearMessage();
  try {
    await loadBindings();
  } catch (error) {
    showMessage(error.message, "error");
  }
});

loadSession()
  .then(async (session) => {
    if (session) {
      await loadModels();
      await loadBindings();
    }
  })
  .catch((error) => showLoginMessage(error.message, "error"));
