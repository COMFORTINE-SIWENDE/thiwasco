const THIWASCO_TOKEN_KEY = "thiwasco_token";

const appState = {
  token: sessionStorage.getItem(THIWASCO_TOKEN_KEY) || "",
  user: null,
};

const $ = (selector) => document.querySelector(selector);

function toast(message) {
  const node = $("#toast");
  if (!node) return;
  node.textContent = message;
  node.hidden = false;
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => {
    node.hidden = true;
  }, 3600);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (appState.token) {
    headers.Authorization = `Bearer ${appState.token}`;
  }
  const response = await fetch(path, {
    ...options,
    headers,
    body: options.body !== undefined && headers["Content-Type"] === "application/json" ? JSON.stringify(options.body) : options.body,
  });
  const text = await response.text();
  const payload = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new Error(payload?.error || `Request failed with ${response.status}`);
  }
  return payload;
}

function saveSession(token, user) {
  appState.token = token;
  appState.user = user || null;
  sessionStorage.setItem(THIWASCO_TOKEN_KEY, token);
}

function clearSession() {
  appState.token = "";
  appState.user = null;
  sessionStorage.removeItem(THIWASCO_TOKEN_KEY);
}

function formPayload(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function fmtDate(value) {
  if (!value) return "-";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function statusClass(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9_-]/g, "");
}

function rowEmpty(target, columns, text) {
  target.innerHTML = `<tr><td colspan="${columns}" class="muted">${text}</td></tr>`;
}
