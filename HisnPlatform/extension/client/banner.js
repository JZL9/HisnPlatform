/* Shows a warning card when HISN rates the site as suspicious or dangerous. Built in a closed
   shadow root so the page cannot restyle or hide it, and with textContent only (no HTML from the network).
   Styles go in through a constructed stylesheet, which a site's Content-Security-Policy does not block. */
const HISN_CSS = `
  :host { all: initial; }
  .card {
    --tone: #c4561a;
    --ink: #14201c; --muted: #4e5d57; --glass: rgba(255, 255, 255, 0.82); --edge: rgba(255, 255, 255, 0.9);
    --button: #14201c; --button-ink: #ffffff; --focus: #c98a1b;
    position: fixed; z-index: 2147483647; inset-block-start: 14px; inset-inline: 0; margin-inline: auto;
    width: min(560px, calc(100vw - 28px)); box-sizing: border-box;
    display: grid; grid-template-columns: auto 1fr; gap: 4px 14px; align-items: start;
    padding: 18px 20px; border-radius: 20px; border: 1px solid var(--edge);
    border-inline-start: 6px solid var(--tone);
    background: linear-gradient(160deg, rgba(255, 255, 255, 0.4), transparent 45%), var(--glass);
    -webkit-backdrop-filter: blur(22px) saturate(170%); backdrop-filter: blur(22px) saturate(170%);
    box-shadow: 0 24px 60px -18px rgba(15, 30, 26, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.9);
    color: var(--ink); font: 15px/1.55 "IBM Plex Sans Arabic", system-ui, -apple-system, "Segoe UI", sans-serif;
    text-align: start;
  }
  .card.danger { --tone: #c3262a; }
  .card.preview { position: static; width: auto; padding: 10px 12px; border-radius: 12px; box-shadow: none; }
  @supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) { .card { --glass: #f8faf9; } }
  @media (prefers-color-scheme: dark) {
    .card {
      --tone: #f18a59; --ink: #e9f1ed; --muted: #a5b6af; --glass: rgba(16, 34, 31, 0.84); --edge: rgba(255, 255, 255, 0.12);
      --button: #e9f1ed; --button-ink: #0b1c1a;
      background: linear-gradient(160deg, rgba(255, 255, 255, 0.06), transparent 45%), var(--glass);
      box-shadow: 0 24px 60px -18px rgba(0, 0, 0, 0.8), inset 0 1px 0 rgba(255, 255, 255, 0.08);
    }
    .card.danger { --tone: #ff6b6b; }
  }
  @media (prefers-reduced-transparency: reduce) {
    .card { -webkit-backdrop-filter: none; backdrop-filter: none; background: var(--glass); --glass: #f8faf9; }
  }
  @media (prefers-reduced-transparency: reduce) and (prefers-color-scheme: dark) { .card { --glass: #10221f; } }
  @media (prefers-reduced-motion: no-preference) {
    .card { animation: hisn-in 320ms cubic-bezier(0.2, 0.8, 0.2, 1); }
    @keyframes hisn-in { from { opacity: 0; transform: translateY(-12px) scale(0.98); } }
  }
  @media (forced-colors: active) { .card { border: 2px solid CanvasText; } }
  .icon {
    grid-row: span 2; display: grid; place-items: center; width: 44px; height: 44px; border-radius: 50%;
    color: var(--tone); background: color-mix(in srgb, var(--tone) 15%, transparent);
  }
  .icon svg { width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
  .brand { margin: 0; font-size: 12.5px; color: var(--muted); }
  .title { margin: 0; font-size: 19px; font-weight: 600; line-height: 1.3; }
  .site { grid-column: 2; margin: 2px 0 0; font-size: 14px; color: var(--muted); overflow-wrap: anywhere; unicode-bidi: isolate; direction: ltr; }
  [dir="rtl"] .site { text-align: end; }
  ul { grid-column: 1 / -1; margin: 12px 0 0; padding: 0; list-style: none; }
  li { position: relative; padding-block: 6px; padding-inline-start: 18px; border-block-start: 1px solid color-mix(in srgb, var(--ink) 12%, transparent); }
  li::before { content: ""; position: absolute; inset-inline-start: 3px; top: 0.95em; width: 7px; height: 7px; border-radius: 50%; background: var(--tone); }
  .actions { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
  button { font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; padding: 8px 18px; border-radius: 999px; }
  .leave { color: var(--button-ink); background: var(--button); border: 1px solid var(--button); }
  .stay { color: var(--ink); background: transparent; border: 1px solid color-mix(in srgb, var(--ink) 30%, transparent); }
  button:hover { filter: brightness(1.1); }
  button:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
`;
const HISN_ICONS = {
  warning: "M12 3.5l9.5 16.5h-19z M12 10v4.5 M12 17.2v.01",
  danger: "M8.2 3h7.6L21 8.2v7.6L15.8 21H8.2L3 15.8V8.2z M9 9l6 6 M15 9l-6 6",
};

function hisnStyle(root) {
  try {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(HISN_CSS);
    root.adoptedStyleSheets = [sheet];
  } catch (error) {
    const style = document.createElement("style");
    style.textContent = HISN_CSS;
    root.append(style);
  }
}

function showHisnWarning(verdict, container = document.documentElement) {
  const preview = container !== document.documentElement;
  const arabic = navigator.language.startsWith("ar");
  const danger = verdict.level === "danger";
  const host = document.createElement("div");
  if (!preview) host.id = "hisn-site-guard";
  const root = host.attachShadow({ mode: "closed" });
  hisnStyle(root);

  const card = document.createElement("div");
  card.classList.add("card");
  if (danger) card.classList.add("danger");
  if (preview) card.classList.add("preview");
  card.setAttribute("role", preview ? "alert" : "alertdialog");
  if (!preview) card.setAttribute("aria-labelledby", "hisn-title");
  card.dir = arabic ? "rtl" : "ltr";
  card.lang = arabic ? "ar" : "en";

  const icon = document.createElement("span");
  icon.className = "icon";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", HISN_ICONS[danger ? "danger" : "warning"]);
  svg.append(path);
  icon.append(svg);

  const heading = document.createElement("div");
  const brand = document.createElement("p");
  brand.className = "brand";
  brand.textContent = arabic ? "حارس المواقع من حصن" : "HISN Site Guard";
  const title = document.createElement("p");
  title.className = "title";
  title.id = "hisn-title";
  title.textContent = verdict.label;
  heading.append(brand, title);

  const site = document.createElement("p");
  site.className = "site";
  site.textContent = verdict.host;

  const list = document.createElement("ul");
  for (const reason of verdict.reasons || []) {
    const item = document.createElement("li");
    item.dir = "auto";
    item.textContent = reason.text;
    list.append(item);
  }

  const actions = document.createElement("div");
  actions.className = "actions";
  const leave = document.createElement("button");
  leave.type = "button";
  leave.className = "leave";
  leave.textContent = arabic ? "ارجع للخلف" : "Go back";
  leave.addEventListener("click", () => {
    if (history.length > 1) history.back();
    else location.replace("about:blank");
  });
  const stay = document.createElement("button");
  stay.type = "button";
  stay.className = "stay";
  stay.textContent = preview ? (arabic ? "إغلاق المعاينة" : "Dismiss preview") :
    (arabic ? "فهمت، أكمل" : "I understand, continue");
  stay.addEventListener("click", () => host.remove());
  if (!preview) actions.append(leave);
  actions.append(stay);

  card.append(icon, heading, site, list, actions);
  if (!list.childElementCount) list.remove();
  root.append(card);
  container.append(host);
  if (!preview) leave.focus({ preventScroll: true });
}

chrome.runtime.onMessage.addListener((message) => {
  if (message.type === "hisn-verdict" && !document.getElementById("hisn-site-guard")) showHisnWarning(message.verdict);
});
