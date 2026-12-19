const AR = navigator.language.startsWith("ar");
const TEXT = AR ? {
  brand: "حصن", title: "حارس المواقع", activateTitle: "فعّل الحماية",
  activateHelp: "أدخل مفتاح التفعيل من مساحة عمل حصن الخاصة بشركتك.", key: "مفتاح التفعيل",
  device: "اسم هذا الجهاز (اختياري)", activateButton: "تفعيل", workspace: "مساحة العمل", until: "مفعّل حتى",
  deactivate: "إيقاف التفعيل على هذا المتصفح", unknown: "افتح موقعًا لفحصه.", testWarnings: "اختبار التحذيرات",
} : {
  brand: "HISN", title: "Site Guard", activateTitle: "Turn on protection",
  activateHelp: "Enter the activation key from your company's HISN workspace.", key: "Activation key",
  device: "Name for this device (optional)", activateButton: "Activate", workspace: "Workspace", until: "Active until",
  deactivate: "Deactivate on this browser", unknown: "Open a website to check it.", testWarnings: "Test warnings",
};
document.documentElement.lang = AR ? "ar" : "en";
document.documentElement.dir = AR ? "rtl" : "ltr";
for (const node of document.querySelectorAll("[data-t]")) node.textContent = TEXT[node.dataset.t];
document.querySelector(".test-link").addEventListener("click", async () => {
  await chrome.tabs.create({ url: chrome.runtime.getURL("test-warnings.html") });
  window.close();
});

async function render() {
  const s = await chrome.storage.local.get(["token", "expiresAt", "workspace", "lastError"]);
  const active = Boolean(s.token) && Date.parse(s.expiresAt || 0) > Date.now();
  document.getElementById("activate").hidden = active;
  document.getElementById("active").hidden = !active;
  document.getElementById("error").textContent = active ? "" : (s.lastError || "");
  if (!active) return;
  document.getElementById("workspace").textContent = s.workspace || "";
  document.getElementById("until").textContent = new Date(s.expiresAt).toLocaleDateString(navigator.language);
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const stored = tab ? await chrome.storage.session.get("tab:" + tab.id) : {};
  const entry = tab && stored["tab:" + tab.id];
  const verdict = entry && tab.status === "complete" && !tab.pendingUrl &&
    entry.origin === checkOrigin(tab.url) ? entry.verdict : null;
  const box = document.getElementById("verdict");
  const list = document.getElementById("reasons");
  list.replaceChildren();
  const level = verdict ? verdict.level : "unknown";
  box.dataset.level = level;
  document.getElementById("verdictIcon").setAttribute("href", "#i-" + level);
  document.getElementById("verdictLabel").textContent = verdict ? verdict.label : TEXT.unknown;
  document.getElementById("verdictHost").textContent = verdict ? verdict.host : "";
  if (!verdict) return;
  for (const reason of verdict.reasons) {
    const item = document.createElement("li");
    item.dir = "auto";
    item.textContent = reason.text;
    list.append(item);
  }
}

document.getElementById("activateForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = await chrome.runtime.sendMessage({
    type: "hisn-activate", key: document.getElementById("key").value.trim(), label: document.getElementById("label").value.trim(),
  });
  document.getElementById("error").textContent = result.ok ? "" : (result.data.message || result.data.error || "");
  render();
});
document.getElementById("deactivate").addEventListener("click", async () => {
  await chrome.runtime.sendMessage({ type: "hisn-deactivate" });
  render();
});
render();
