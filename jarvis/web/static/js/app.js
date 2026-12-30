/**
 * J.A.R.V.I.S. HUD Controller
 * Gestiona WebSocket en tiempo real, controles de voz, agenda, integraciones y chat.
 */
(() => {
  const $ = (id) => document.getElementById(id);

  const MODE_LABELS = {
    starting: "ARRANCANDO",
    idle: "REPOSO",
    listening: "ESCUCHANDO",
    thinking: "PROCESANDO",
    speaking: "HABLANDO",
    error: "SIN CONEXIÓN",
  };

  let ws = null;
  let reconnectTimer = null;
  let appState = {
    mode: "starting",
    mic_enabled: false,
    tts_muted: false,
    actions: [],
  };

  // --- Reloj HUD ---
  function updateClock() {
    const now = new Date();
    $("hud-clock").textContent = now.toLocaleTimeString("es-ES", {
      hour: "2-digit",
      minute: "2-digit",
    });
    $("hud-date").textContent = now.toLocaleDateString("es-ES", {
      weekday: "short",
      day: "2-digit",
      month: "short",
    });
  }
  updateClock();
  setInterval(updateClock, 1000);

  // --- Renderizado de estado ---
  function applyState(state) {
    if (!state) return;
    appState = { ...appState, ...state };

    const indicator = $("mode-indicator");
    indicator.dataset.mode = appState.mode || "idle";
    $("mode-label").textContent = MODE_LABELS[appState.mode] || appState.mode.toUpperCase();

    if (window.JarvisCore) {
      window.JarvisCore.setMode(appState.mode);
      window.JarvisCore.setLevel(appState.audio_level || 0);
    }

    if (appState.last_user_text) {
      $("transcript-user").textContent = `«${appState.last_user_text}»`;
    }
    if (appState.last_assistant_text) {
      $("transcript-assistant").textContent = appState.last_assistant_text;
    }

    $("btn-mic").classList.toggle("active", Boolean(appState.mic_enabled));
    $("btn-mute").classList.toggle("muted", Boolean(appState.tts_muted));

    if (Array.isArray(appState.actions)) {
      renderActions(appState.actions);
    }
  }

  function renderActions(actions) {
    const list = $("actions-list");
    list.innerHTML = "";
    if (!actions.length) {
      list.innerHTML = '<li class="empty-state">Sin actividad registrada.</li>';
      return;
    }
    for (const item of actions.slice(0, 12)) {
      const li = document.createElement("li");
      const time = document.createElement("span");
      time.className = "action-time";
      time.textContent = item.time || "";
      const desc = document.createElement("span");
      desc.className = "action-desc";
      desc.textContent = item.description || "";
      li.append(time, desc);
      list.appendChild(li);
    }
  }

  function renderAgendaGroup(ulId, items) {
    const ul = $(ulId);
    ul.innerHTML = "";
    if (!items || !items.length) {
      ul.innerHTML = '<li class="empty-state">Nada pendiente</li>';
      return;
    }
    for (const item of items) {
      const li = document.createElement("li");

      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.className = "agenda-check";
      cb.checked = Boolean(item.completed);
      cb.addEventListener("change", () => toggleAgendaItem(item.id));

      const textWrap = document.createElement("div");
      textWrap.className = "agenda-text";
      textWrap.textContent = item.title;
      const when = [item.due_date, item.due_time].filter(Boolean).join(" · ");
      if (when) {
        const meta = document.createElement("span");
        meta.className = "agenda-when";
        meta.textContent = when;
        textWrap.appendChild(meta);
      }

      const delBtn = document.createElement("button");
      delBtn.className = "agenda-del";
      delBtn.type = "button";
      delBtn.title = "Eliminar";
      delBtn.textContent = "×";
      delBtn.addEventListener("click", () => deleteAgendaItem(item.id));

      li.append(cb, textWrap, delBtn);
      ul.appendChild(li);
    }
  }

  function renderAgenda(agenda) {
    if (!agenda) return;
    renderAgendaGroup("agenda-today", agenda.today);
    renderAgendaGroup("agenda-upcoming", agenda.upcoming);
    renderAgendaGroup("agenda-undated", agenda.undated);
    const total =
      (agenda.today?.length || 0) +
      (agenda.upcoming?.length || 0) +
      (agenda.undated?.length || 0);
    $("agenda-count").textContent = String(total);
  }

  function renderCalendar(events) {
    const ul = $("calendar-list");
    ul.innerHTML = "";
    if (!events || !events.length) {
      ul.innerHTML =
        '<li class="empty-state">Sin eventos próximos o calendario sin conectar.</li>';
      return;
    }
    for (const ev of events) {
      const li = document.createElement("li");
      const time = document.createElement("span");
      time.className = "event-time";
      time.textContent = ev.start || "";
      const summary = document.createElement("span");
      summary.textContent = ev.summary || "Evento";
      li.append(time, summary);
      ul.appendChild(li);
    }
  }

  function renderPlugins(plugins) {
    const container = $("plugins-list");
    container.innerHTML = "";
    $("plugins-count").textContent = String(plugins.length);

    for (const p of plugins) {
      const card = document.createElement("div");
      card.className = "plugin-card";

      const top = document.createElement("div");
      top.className = "plugin-top";

      const name = document.createElement("span");
      name.className = "plugin-name";
      name.textContent = p.display_name;

      const label = document.createElement("label");
      label.className = "switch";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.checked = Boolean(p.enabled);
      input.addEventListener("change", () => togglePlugin(p.name, input.checked));
      const slider = document.createElement("span");
      slider.className = "slider";
      label.append(input, slider);

      top.append(name, label);

      const status = document.createElement("p");
      status.className = `plugin-status ${p.configured ? "ready" : "setup"}`;
      status.textContent = p.status_message;

      card.append(top, status);
      container.appendChild(card);

      if (p.name === "calendar") {
        $("calendar-status").textContent = p.configured ? "Conectado" : "Configurar";
      }
    }
  }

  function appendChatMessage(msg) {
    const container = $("chat-history");
    const div = document.createElement("div");
    div.className = `msg-bubble ${msg.role === "user" ? "user" : "assistant"}`;
    div.textContent = msg.content;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
  }

  function renderHistory(messages) {
    const container = $("chat-history");
    container.innerHTML = "";
    if (!messages || !messages.length) {
      container.innerHTML = '<p class="empty-state">Aún no hay mensajes.</p>';
      return;
    }
    for (const m of messages) {
      appendChatMessage(m);
    }
  }

  function applyBootstrap(data) {
    if (data.identity?.assistant_name) {
      $("assistant-title").textContent = data.identity.assistant_name.toUpperCase();
    }
    if (data.models) {
      $("model-badge").textContent = `${data.models.llm_provider} · ${data.models.llm_model}`;
    }
    applyState(data.state);
    renderAgenda(data.agenda);
    renderCalendar(data.calendar_events);
    renderPlugins(data.plugins || []);
    renderHistory(data.messages || []);
  }

  // --- API helpers ---
  async function sendChat(text) {
    const clean = text.trim();
    if (!clean) return;

    const btn = $("btn-send");
    btn.disabled = true;
    try {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ action: "chat", message: clean, speak: true }));
      } else {
        await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: clean, speak: true }),
        });
      }
    } finally {
      btn.disabled = false;
    }
  }

  async function toggleAgendaItem(id) {
    await fetch(`/api/agenda/${id}/toggle`, { method: "POST" });
  }

  async function deleteAgendaItem(id) {
    await fetch(`/api/agenda/${id}`, { method: "DELETE" });
  }

  async function togglePlugin(name, enabled) {
    await fetch(`/api/plugins/${name}/toggle`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
  }

  // --- WebSocket en tiempo real ---
  function connectWS() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);

    ws.onopen = () => {
      $("ws-status").textContent = "LIVE";
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    };

    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      switch (msg.type) {
        case "bootstrap":
          applyBootstrap(msg.payload);
          break;
        case "state.changed":
          applyState(msg.payload);
          break;
        case "audio.level":
          if (window.JarvisCore) window.JarvisCore.setLevel(msg.payload.level);
          break;
        case "agenda.updated":
          renderAgenda(msg.payload);
          break;
        case "plugins.updated":
          renderPlugins(msg.payload.plugins || []);
          break;
        case "action.recorded":
          appState.actions = [msg.payload, ...(appState.actions || [])].slice(0, 15);
          renderActions(appState.actions);
          break;
        case "chat.message": {
          const hist = $("chat-history");
          if (hist.querySelector(".empty-state")) hist.innerHTML = "";
          appendChatMessage(msg.payload);
          break;
        }
        case "chat.cleared":
          renderHistory([]);
          break;
      }
    };

    ws.onclose = () => {
      $("ws-status").textContent = "OFFLINE";
      applyState({ mode: "error", audio_level: 0 });
      reconnectTimer = setTimeout(connectWS, 2000);
    };
  }

  // --- Eventos UI ---
  $("chat-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $("chat-input");
    const text = input.value;
    input.value = "";
    await sendChat(text);
  });

  $("quick-prompts").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-prompt]");
    if (!btn) return;
    sendChat(btn.dataset.prompt);
  });

  $("agenda-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $("agenda-input");
    const title = input.value.trim();
    if (!title) return;
    input.value = "";
    await fetch("/api/agenda", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    });
  });

  $("btn-mic").addEventListener("click", async () => {
    const next = !appState.mic_enabled;
    const res = await fetch("/api/controls/mic", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: next }),
    });
    const data = await res.json();
    applyState({ mic_enabled: data.mic_enabled });
  });

  $("btn-mute").addEventListener("click", async () => {
    const next = !appState.tts_muted;
    const res = await fetch("/api/controls/mute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: next }),
    });
    const data = await res.json();
    applyState({ tts_muted: data.tts_muted });
  });

  $("btn-stop").addEventListener("click", async () => {
    await fetch("/api/controls/interrupt", { method: "POST" });
  });

  const drawer = $("history-drawer");
  $("btn-history").addEventListener("click", () => {
    drawer.classList.toggle("open");
    drawer.setAttribute("aria-hidden", String(!drawer.classList.contains("open")));
  });
  $("btn-close-drawer").addEventListener("click", () => {
    drawer.classList.remove("open");
    drawer.setAttribute("aria-hidden", "true");
  });
  $("btn-clear-chat").addEventListener("click", async () => {
    await fetch("/api/messages", { method: "DELETE" });
  });

  connectWS();
})();
