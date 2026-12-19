/* HISN Site Guard: checks the site in each tab with HISN and colours the icon.
   Only the site's origin (scheme and host) is sent to HISN, never the page path or contents. */
importScripts("config.js", "api-client.js", "test-sites.js");
const CACHE_MS = 60 * 60 * 1000;
const BADGE = {
  safe: { text: "", color: "#13804a" },
  caution: { text: "!", color: "#a66d00" },
  warning: { text: "!!", color: "#c4561a" },
  danger: { text: "X", color: "#c3262a" },
  unknown: { text: "", color: "#66736e" },
  off: { text: "OFF", color: "#66736e" },
};
const cache = new Map();
const tabChecks = new Map();

async function state() {
  return chrome.storage.local.get(["token", "expiresAt", "workspace", "deviceId"]);
}

async function deactivate(reason, message) {
  await chrome.storage.local.remove(["token", "expiresAt", "workspace", "policy"]);
  await chrome.storage.local.set({ lastError: message || reason || "" });
  cache.clear();
}

// The workspace's warning settings. A new version can change verdicts (trusted sites), so forget old ones.
async function savePolicy(policy) {
  if (!policy || typeof policy !== "object") return;
  const { policy: current } = await chrome.storage.local.get("policy");
  if (!current || current.version !== policy.version) cache.clear();
  await chrome.storage.local.set({ policy });
}

async function syncStatus() {
  const s = await state();
  if (!s.token) return { ok: false };
  const result = await api("status", {}, s.token);
  if (result.status === 403) await deactivate(result.data.error, result.data.message);
  else if (result.ok) {
    await chrome.storage.local.set({ expiresAt: result.data.expires_at, workspace: result.data.workspace });
    await savePolicy(result.data.policy);
  }
  return { ok: result.ok };
}

function isActive(s) {
  return Boolean(s.token) && Date.parse(s.expiresAt || 0) > Date.now();
}

function setBadge(tabId, level) {
  const badge = BADGE[level] || BADGE.off;
  chrome.action.setBadgeText({ tabId, text: badge.text });
  chrome.action.setBadgeBackgroundColor({ tabId, color: badge.color });
}

function clearTab(tabId) {
  tabChecks.delete(tabId);
  setBadge(tabId, "unknown");
  chrome.storage.session.remove("tab:" + tabId);
}

async function checkTab(tabId, url) {
  const origin = checkOrigin(url);
  if (!origin) return;
  const check = Symbol();
  tabChecks.set(tabId, check);
  const s = await state();
  if (tabChecks.get(tabId) !== check) return;
  if (!isActive(s)) {
    if (s.token) await deactivate("expired", "");
    setBadge(tabId, "off");
    return;
  }
  let verdict = cache.get(origin);
  if (!verdict || verdict.until < Date.now()) {
    try {
      const result = await api("check", { url: origin }, s.token);
      if (tabChecks.get(tabId) !== check) return;
      if (result.status === 403) {
        await deactivate(result.data.error, result.data.message);
        setBadge(tabId, "off");
        return;
      }
      if (!result.ok) return;
      await savePolicy(result.data.policy);
      if (tabChecks.get(tabId) !== check) return;
      verdict = { ...result.data, until: Date.now() + Math.min(result.data.cache_seconds || 3600, 3600) * 1000 };
      cache.set(origin, verdict);
      if (result.data.expires_at) chrome.storage.local.set({ expiresAt: result.data.expires_at });
    } catch (error) {
      return;
    }
  }
  const currentTab = await chrome.tabs.get(tabId).catch(() => null);
  if (tabChecks.get(tabId) !== check || !currentTab || currentTab.url !== url || currentTab.pendingUrl) return;
  setBadge(tabId, verdict.level);
  await chrome.storage.session.set({ ["tab:" + tabId]: { origin, verdict } });
  if (tabChecks.get(tabId) === check && (verdict.level === "warning" || verdict.level === "danger")) {
    const { policy } = await chrome.storage.local.get("policy");
    if (tabChecks.get(tabId) !== check) return;
    chrome.tabs.sendMessage(tabId, { type: "hisn-verdict", url, verdict, policy: policy || {} }).catch(() => {});
  }
}

chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status === "loading" || info.url) clearTab(tabId);
  if (info.status === "complete" || (info.url && tab.status === "complete")) checkTab(tabId, tab.url);
});
chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  const tab = await chrome.tabs.get(tabId).catch(() => null);
  if (tab?.status === "complete" && !tab.pendingUrl) checkTab(tabId, tab.url);
});
chrome.tabs.onRemoved.addListener((tabId) => {
  tabChecks.delete(tabId);
  chrome.storage.session.remove("tab:" + tabId);
});

// Re-check the licence daily; a cancelled subscription switches the extension off.
chrome.runtime.onInstalled.addListener(async () => {
  chrome.alarms.create("hisn-status", { periodInMinutes: 24 * 60 });
  const s = await state();
  if (!s.deviceId) chrome.storage.local.set({ deviceId: crypto.randomUUID() });
});
chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== "hisn-status") return;
  try {
    await syncStatus();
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
          await savePolicy(result.data.policy);
          cache.clear();
        }
        reply(result);
      } catch (error) {
        reply({ ok: false, data: { message: "HISN could not be reached. Check your connection." } });
      }
    })();
    return true;
  }
  if (message.type === "hisn-sync") {
    syncStatus().then(reply, () => reply({ ok: false }));
    return true;
  }
  if (message.type === "hisn-deactivate") {
    deactivate("", "").then(() => reply({ ok: true }));
    return true;
  }
  return false;
});
