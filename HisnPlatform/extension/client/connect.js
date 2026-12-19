/* Runs only on HISN's own extension page. Activates this browser with the workspace key shown there,
   so nobody has to copy or type it, and tells the page that the extension is installed.
   On a demo workspace the page has an "Add to browser" button: activation waits for that one click. */
(async () => {
  const keyNode = document.querySelector("[data-extension-key]");
  const status = document.querySelector("[data-extension-status]");
  const panel = document.querySelector("[data-install-panel]");
  const button = panel && panel.querySelector("[data-extension-install]");
  const ar = document.documentElement.lang === "ar";
  const say = (state, text) => {
    if (!status) return;
    status.hidden = false;
    status.dataset.state = state;
    status.textContent = text;
  };
  const failed = (result) => (result && result.data && result.data.message) || (ar ? "تعذّر التفعيل." : "Activation failed.");
  const activate = () => chrome.runtime.sendMessage({
    type: "hisn-activate", key: keyNode.textContent.trim(), label: navigator.userAgentData?.platform || navigator.platform || "",
  });

  const s = await chrome.storage.local.get(["token", "expiresAt"]);
  if (s.token && Date.parse(s.expiresAt || 0) > Date.now()) {
    chrome.runtime.sendMessage({ type: "hisn-sync" }).catch(() => {}); // Pick up new warning settings now.
    if (panel) {
      panel.dataset.state = "active";
      return;
    }
    say("active", ar ? "الإضافة مثبتة ومفعّلة على هذا المتصفح." : "The extension is installed and active on this browser.");
    return;
  }
  if (!keyNode) return;

  if (button) {
    panel.dataset.state = "ready";
    button.addEventListener("click", async () => {
      if (panel.dataset.state !== "ready") return;
      panel.dataset.state = "installing";
      if (status) status.hidden = true;
      const pause = new Promise((resolve) => setTimeout(resolve, 1600)); // Long enough to see each step.
      const [result] = await Promise.all([activate().catch(() => null), pause]);
      if (result && result.ok) {
        panel.dataset.state = "active";
      } else {
        panel.dataset.state = "ready";
        say("error", failed(result));
      }
    });
    return;
  }

  const result = await activate();
  if (result && result.ok) {
    say("active", ar ? "تم تفعيل الإضافة على هذا المتصفح." : "Done: the extension is now active on this browser.");
  } else {
    say("error", failed(result));
  }
})();
