/* HISN Site Guard: checks the site in each tab with HISN and colours the icon.
   Only the site's origin (scheme and host) is sent to HISN, never the page path or contents. */
importScripts("config.js");

const SERVER = self.HISN_CONFIG.server;
const CACHE_MS = 60 * 60 * 1000;
const BADGE = {
  safe: { text: "", color: "#1f7a4d" },
  caution: { text: "!", color: "#b58100" },
  warning: { text: "!!", color: "#d0621b" },
  danger: { text: "X", color: "#c62828" },
  off: { text: "OFF", color: "#6c757d" },
};
const cache = new Map();

async function state() {
  return chrome.storage.local.get(["token", "expiresAt", "workspace", "deviceId"]);
}

async function deactivate(reason, message) {
  await chrome.storage.local.remove(["token", "expiresAt", "workspace"]);
  await chrome.storage.local.set({ lastError: message || reason || "" });
  cache.clear();
}

function isActive(s) {
  return Boolean(s.token) && Date.parse(s.expiresAt || 0) > Date.now();
}

async function api(path, body, token) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(SERVER + "/api/extension/" + path + "/", {
    method: "POST", headers, body: JSON.stringify({ ...body, lang: navigator.language }),
    credentials: "omit", cache: "no-store",
  });
  const data = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, data };
}

function setBadge(tabId, level) {
  const badge = BADGE[level] || BADGE.off;
  chrome.action.setBadgeText({ tabId, text: badge.text });
  chrome.action.setBadgeBackgroundColor({ tabId, color: badge.color });
}

async function checkTab(tabId, url) {
  let origin;
  try {
    const parsed = new URL(url);
    if (!["http:", "https:"].includes(parsed.protocol)) return;
    origin = parsed.origin;
  } catch (error) {
    return;
  }
  if (origin === new URL(SERVER).origin) return;
  const s = await state();
  if (!isActive(s)) {
    if (s.token) await deactivate("expired", "");
    setBadge(tabId, "off");
    return;
  }
  let verdict = cache.get(origin);
  if (!verdict || verdict.until < Date.now()) {
    try {
      const result = await api("check", { url: origin }, s.token);
      if (result.status === 403) {
        await deactivate(result.data.error, result.data.message);
        setBadge(tabId, "off");
        return;
      }
      if (!result.ok) return;
      verdict = { ...result.data, until: Date.now() + Math.min(result.data.cache_seconds || 3600, 3600) * 1000 };
      cache.set(origin, verdict);
      if (result.data.expires_at) chrome.storage.local.set({ expiresAt: result.data.expires_at });
    } catch (error) {
      return; // Offline: leave the icon as it is.
    }
  }
  setBadge(tabId, verdict.level);
  await chrome.storage.session.set({ ["tab:" + tabId]: verdict });
  if (verdict.level === "warning" || verdict.level === "danger") {
    chrome.tabs.sendMessage(tabId, { type: "hisn-verdict", verdict }).catch(() => {});
  }
}

chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status === "complete" && tab.url) checkTab(tabId, tab.url);
});
chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  const tab = await chrome.tabs.get(tabId);
  if (tab.url) checkTab(tabId, tab.url);
});
chrome.tabs.onRemoved.addListener((tabId) => chrome.storage.session.remove("tab:" + tabId));

// Re-check the licence daily; a cancelled subscription switches the extension off.
chrome.runtime.onInstalled.addListener(async () => {
  chrome.alarms.create("hisn-status", { periodInMinutes: 24 * 60 });
  const s = await state();
  if (!s.deviceId) chrome.storage.local.set({ deviceId: crypto.randomUUID() });
});
chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== "hisn-status") return;
  const s = await state();
  if (!s.token) return;
  try {
    const result = await api("status", {}, s.token);
    if (result.status === 403) await deactivate(result.data.error, result.data.message);
    else if (result.ok) chrome.storage.local.set({ expiresAt: result.data.expires_at, workspace: result.data.workspace });
  } catch (error) {
    /* Offline: the stored expiry still switches the extension off on time. */
  }
});

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message.type === "hisn-activate") {
    (async () => {
      const s = await state();
      const deviceId = s.deviceId || crypto.randomUUID();
      try {
        const result = await api("activate", { key: message.key, label: message.label, device_id: deviceId });
        if (result.ok) {
          await chrome.storage.local.set({ deviceId, token: result.data.token, expiresAt: result.data.expires_at,
                                           workspace: result.data.workspace, lastError: "" });
          cache.clear();
        }
        reply(result);
      } catch (error) {
        reply({ ok: false, data: { message: "HISN could not be reached. Check your connection." } });
      }
    })();
    return true;
  }
  if (message.type === "hisn-deactivate") {
    deactivate("", "").then(() => reply({ ok: true }));
    return true;
  }
  return false;
});
