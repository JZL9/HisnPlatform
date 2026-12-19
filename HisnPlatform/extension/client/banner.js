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
  button, .report { font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; padding: 8px 18px; border-radius: 999px; }
  .leave { color: var(--button-ink); background: var(--button); border: 1px solid var(--button); }
  .stay, .report { color: var(--ink); background: transparent; border: 1px solid color-mix(in srgb, var(--ink) 30%, transparent); }
  .report { display: inline-flex; align-items: center; text-decoration: none; }
  button:hover, .report:hover { filter: brightness(1.1); }
  button:focus-visible, .report:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
  .top { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
  .mark {
    display: grid; place-items: center; flex: none; width: 30px; height: 30px; border-radius: 9px;
    background: var(--brand); color: var(--brand-ink); font-weight: 700; font-size: 15px;
  }
  .company { font-weight: 600; font-size: 14px; overflow-wrap: anywhere; }
  .chip {
    margin-inline-start: auto; padding: 2px 10px; border-radius: 999px; font-size: 12px;
    color: var(--muted); border: 1px dashed color-mix(in srgb, var(--ink) 35%, transparent);
  }
  .note {
    grid-column: 1 / -1; margin: 12px 0 0; padding: 10px 12px; border-radius: 12px; font-size: 14px;
    border-inline-start: 4px solid var(--brand); background: color-mix(in srgb, var(--brand) 12%, transparent);
  }
  .blocked { grid-column: 1 / -1; margin: 10px 0 0; font-weight: 600; color: var(--tone); }
  .shield {
    position: fixed; z-index: 2147483647; inset: 0; display: grid; place-items: center; padding: 14px;
    background: rgba(8, 18, 16, 0.78); -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px);
  }
  .shield .card { position: relative; inset: auto; margin: 0; width: min(600px, 100%); }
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

const HISN_DEFAULT_ACCENT = "#0b6b50";

function hisnAccent(value) {
  const color = /^#[0-9a-f]{6}$/i.test(value || "") ? value : HISN_DEFAULT_ACCENT;
  const [r, g, b] = [1, 3, 5].map((index) => {
    const channel = parseInt(color.slice(index, index + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  const light = 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.4;
  return { color, ink: light ? "#14201c" : "#ffffff" };
}

// Only email addresses and https:// pages, whatever the policy says.
function hisnReportLink(report, verdict, arabic) {
  if (!report || typeof report.address !== "string") return null;
  if (report.kind === "url") return /^https:\/\//i.test(report.address) ? report.address : null;
  if (report.kind !== "email" || !/^[^\s@:/?#]+@[^\s@:/?#]+$/.test(report.address)) return null;
  const subject = arabic ? `موقع مشبوه: ${verdict.host}` : `Suspicious website: ${verdict.host}`;
  const body = arabic ? `حذّرني حارس المواقع من حصن من الموقع ${verdict.host} (${verdict.label}).`
    : `HISN Site Guard warned me about ${verdict.host} (${verdict.label}).`;
  return `mailto:${report.address}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}

/* options.policy: the workspace's warning settings (company, accent, message, report, block_dangerous).
   options.preview: shown on the Test warnings page, where every button only closes the preview. */
function showHisnWarning(verdict, options = {}) {
  const policy = options.policy || {};
  const preview = Boolean(options.preview);
  const arabic = navigator.language.startsWith("ar");
  const danger = verdict.level === "danger";
  const blocking = danger && policy.block_dangerous === true;
  const company = typeof policy.company === "string" ? policy.company.trim() : "";
  document.getElementById("hisn-site-guard")?.remove();

  const host = document.createElement("div");
  host.id = "hisn-site-guard";
  const root = host.attachShadow({ mode: "closed" });
  hisnStyle(root);

  const accent = hisnAccent(policy.accent);
  const card = document.createElement("div");
  card.classList.add("card");
  if (danger) card.classList.add("danger");
  card.style.setProperty("--brand", accent.color);
  card.style.setProperty("--brand-ink", accent.ink);
  card.setAttribute("role", "alertdialog");
  card.setAttribute("aria-labelledby", "hisn-title");
  card.dir = arabic ? "rtl" : "ltr";
  card.lang = arabic ? "ar" : "en";

  const top = document.createElement("div");
  top.className = "top";
  if (company) {
    const mark = document.createElement("span");
    mark.className = "mark";
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = Array.from(company)[0].toUpperCase();
    const name = document.createElement("span");
    name.className = "company";
    name.dir = "auto";
    name.textContent = company;
    top.append(mark, name);
  }
  if (preview) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = arabic ? "معاينة" : "Preview";
    top.append(chip);
  }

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
  title.textContent = blocking ? (arabic ? "تم حظر هذا الموقع" : "This site is blocked") : verdict.label;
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

  const parts = [icon, heading, site, list];
  if (blocking) {
    const blocked = document.createElement("p");
    blocked.className = "blocked";
    blocked.dir = "auto";
    blocked.textContent = company
      ? (arabic ? `حظرت ${company} هذا الموقع لحمايتك.` : `${company} blocks this site to protect you.`)
      : (arabic ? "هذا الموقع محظور لحمايتك." : "This site is blocked to protect you.");
    parts.push(blocked);
  }
  if (typeof policy.message === "string" && policy.message.trim()) {
    const note = document.createElement("p");
    note.className = "note";
    note.dir = "auto";
    note.textContent = policy.message.trim().slice(0, 280);
    parts.push(note);
  }

  const close = () => {
    host.remove();
    document.removeEventListener("keydown", onKey, true);
    if (blocking && !preview && document.body) document.body.inert = false;
  };
  const onKey = (event) => {
    if (event.key === "Escape") close();
  };

  const actions = document.createElement("div");
  actions.className = "actions";
  const leave = document.createElement("button");
  leave.type = "button";
  leave.className = "leave";
  leave.textContent = arabic ? "ارجع للخلف" : "Go back";
  leave.addEventListener("click", () => {
    if (preview) return close();
    if (history.length > 1) history.back();
    else location.replace("about:blank");
  });
  actions.append(leave);
  const reportHref = hisnReportLink(policy.report, verdict, arabic);
  if (reportHref) {
    const report = document.createElement("a");
    report.className = "report";
    report.href = reportHref;
    report.target = "_blank";
    report.rel = "noopener noreferrer";
    report.textContent = arabic ? "أبلغ فريق التقنية" : "Report to IT";
    actions.append(report);
  }
  if (!blocking || preview) {
    const stay = document.createElement("button");
    stay.type = "button";
    stay.className = "stay";
    stay.textContent = preview ? (arabic ? "إغلاق المعاينة" : "Close preview")
      : (arabic ? "فهمت، أكمل" : "I understand, continue");
    stay.addEventListener("click", () => {
      if (!preview) hisnDismissed = true;
      close();
    });
    actions.append(stay);
  }
  parts.push(actions);

  if (top.childElementCount) card.append(top);
  card.append(...parts);
  if (!list.childElementCount) list.remove();
  if (blocking) {
    const shield = document.createElement("div");
    shield.className = "shield";
    shield.append(card);
    root.append(shield);
    if (!preview && document.body) document.body.inert = true; // The page behind cannot be used.
  } else {
    root.append(card);
  }
  document.documentElement.append(host);
  if (preview) document.addEventListener("keydown", onKey, true);
  leave.focus({ preventScroll: true });
}

// Once the person chooses to continue, this page stays quiet: a hash link or an in-app route change
// sends the same verdict again, but it is not news. A new page load starts with a fresh script.
let hisnDismissed = false;

chrome.runtime.onMessage.addListener((message) => {
  if (message.type === "hisn-verdict" && message.url === location.href && !hisnDismissed &&
      !document.getElementById("hisn-site-guard")) {
    showHisnWarning(message.verdict, { policy: message.policy });
  }
});
