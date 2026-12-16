/* Runs only on HISN's own extension page. Activates this browser with the workspace key shown there,
   so nobody has to copy or type it, and tells the page that the extension is installed. */
(async () => {
  const keyNode = document.querySelector("[data-extension-key]");
  const status = document.querySelector("[data-extension-status]");
  const say = (state, text) => {
    if (!status) return;
    status.hidden = false;
    status.dataset.state = state;
    status.textContent = text;
  };
  const ar = document.documentElement.lang === "ar";
  const s = await chrome.storage.local.get(["token", "expiresAt", "workspace"]);
  if (s.token && Date.parse(s.expiresAt || 0) > Date.now()) {
    say("active", ar ? "الإضافة مثبتة ومفعّلة على هذا المتصفح." : "The extension is installed and active on this browser.");
    return;
  }
  if (!keyNode) return;
  const result = await chrome.runtime.sendMessage({
    type: "hisn-activate", key: keyNode.textContent.trim(), label: navigator.userAgentData?.platform || navigator.platform || "",
  });
  if (result && result.ok) {
    say("active", ar ? "تم تفعيل الإضافة على هذا المتصفح." : "Done: the extension is now active on this browser.");
  } else {
    say("error", (result && result.data && result.data.message) || (ar ? "تعذّر التفعيل." : "Activation failed."));
  }
})();
