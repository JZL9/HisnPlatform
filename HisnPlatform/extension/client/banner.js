/* Shows a warning bar when HISN rates the site as suspicious or dangerous. Built in a closed
   shadow root so the page cannot restyle or hide it, and with textContent only (no HTML from the network). */
chrome.runtime.onMessage.addListener((message) => {
  if (message.type !== "hisn-verdict" || document.getElementById("hisn-site-guard")) return;
  const verdict = message.verdict;
  const host = document.createElement("div");
  host.id = "hisn-site-guard";
  const root = host.attachShadow({ mode: "closed" });
  const danger = verdict.level === "danger";
  const style = document.createElement("style");
  style.textContent = `
    .bar { position: fixed; inset: 0 0 auto 0; z-index: 2147483647; padding: 12px 16px; font: 15px/1.5 system-ui, sans-serif;
           color: #fff; background: ${danger ? "#b71c1c" : "#c25e12"}; box-shadow: 0 2px 8px rgba(0,0,0,.3); }
    .title { font-weight: 700; margin: 0 0 4px; } ul { margin: 0; padding-inline-start: 20px; }
    button { margin-top: 8px; font: inherit; padding: 4px 12px; border: 1px solid #fff; background: transparent; color: #fff;
             border-radius: 4px; cursor: pointer; }`;
  const bar = document.createElement("div");
  bar.className = "bar";
  bar.setAttribute("role", "alert");
  bar.dir = "auto";
  const title = document.createElement("p");
  title.className = "title";
  title.textContent = "HISN: " + verdict.label + " (" + verdict.host + ")";
  const list = document.createElement("ul");
  for (const reason of verdict.reasons || []) {
    const item = document.createElement("li");
    item.textContent = reason.text;
    list.append(item);
  }
  const close = document.createElement("button");
  close.type = "button";
  close.textContent = navigator.language.startsWith("ar") ? "فهمت" : "I understand";
  close.addEventListener("click", () => host.remove());
  bar.append(title, list, close);
  root.append(style, bar);
  document.documentElement.append(host);
});
