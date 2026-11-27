/* Shared utilities, API helper, badges, and status telemetry for all portal pages. */

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function apiFetch(path, options = {}) {
  const started = performance.now();
  const resp = await fetch(path, options);
  const elapsed = Math.round(performance.now() - started);

  let data;
  const contentType = resp.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await resp.json();
  } else {
    data = { raw: await resp.text() };
  }

  if (!resp.ok) {
    const detail = data?.detail || JSON.stringify(data);
    throw new Error(`HTTP ${resp.status}: ${detail}`);
  }
  return { data, elapsed, status: resp.status };
}

function priorityBadge(priority) {
  const map = {
    Critical: "badge-critical",
    High: "badge-high",
    Medium: "badge-medium",
    Low: "badge-low",
  };
  const cls = map[priority] || "badge-medium";
  const icon = priority === "Critical" ? "🚨 " : "";
  return `<span class="badge ${cls}">${icon}${escapeHtml(priority)}</span>`;
}

function statusBadge(val) {
  const key = String(val || "").toLowerCase();
  let cls = "badge-pending";
  if (key.includes("resolved") || key.includes("approved")) cls = "badge-resolved";
  else if (key.includes("escalated")) cls = "badge-escalated";
  else if (key.includes("rejected")) cls = "badge-rejected";
  return `<span class="badge ${cls}">${escapeHtml(val)}</span>`;
}

function categoryBadge(cat) {
  return `<span class="badge badge-category">${escapeHtml(cat)}</span>`;
}

async function refreshHeaderTelemetry() {
  const pBackend = document.getElementById("pill-backend");
  const pAi = document.getElementById("pill-ai");
  const pKb = document.getElementById("pill-kb");

  try {
    const { data } = await apiFetch("/api/health");
    if (pBackend) {
      pBackend.textContent = "System: Online";
      pBackend.className = "pill pill-ok";
    }
    if (pAi) {
      if (data.gemini_configured) {
        pAi.textContent = `Gemini Live (${data.gemini_model})`;
        pAi.className = "pill pill-ok";
      } else {
        pAi.textContent = `AI Fallback (${data.active_embedding_provider} embeddings)`;
        pAi.className = "pill pill-warn";
      }
    }
    if (pKb) {
      pKb.textContent = `KB: ${data.kb_documents_count} docs / ${data.kb_chunks_count} chunks`;
      pKb.className = "pill pill-ok";
    }
  } catch {
    if (pBackend) {
      pBackend.textContent = "System: Offline";
      pBackend.className = "pill pill-err";
    }
    if (pAi) {
      pAi.textContent = "AI: Unavailable";
      pAi.className = "pill pill-err";
    }
  }
}

function connectRealtime(onEvent) {
  const pillLive = document.getElementById("pill-live");
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${proto}//${window.location.host}/ws/events`;

  let ws = null;
  let pingTimer = null;
  let retryDelayMs = 1000;

  const setLivePill = (text, cls) => {
    if (!pillLive) return;
    pillLive.textContent = text;
    pillLive.className = `pill ${cls}`;
  };

  function connect() {
    setLivePill("Live Sync: Connecting...", "pill-warn");
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      retryDelayMs = 1000;
      setLivePill("🟢 Live Sync: Active", "pill-ok");
      if (pingTimer) clearInterval(pingTimer);
      pingTimer = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send("ping");
        }
      }, 25000);
    };

    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.event === "pong" || msg.event === "connected") return;
        if (typeof onEvent === "function") {
          onEvent(msg);
        }
      } catch {
        // Ignore malformed non-JSON frame
      }
    };

    ws.onclose = () => {
      if (pingTimer) {
        clearInterval(pingTimer);
        pingTimer = null;
      }
      setLivePill("🟡 Live Sync: Reconnecting...", "pill-warn");
      setTimeout(connect, retryDelayMs);
      retryDelayMs = Math.min(retryDelayMs * 2, 8000);
    };

    ws.onerror = () => {
      if (ws) ws.close();
    };
  }

  connect();
}
