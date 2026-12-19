/* Test warnings: each button shows, at once, the warning your team would get on that kind of site,
   drawn with this workspace's own settings (company mark, message, Report to IT, blocking). Nothing is
   sent to HISN and no site is opened, so it also works offline and on a projector. */
const AR = navigator.language.startsWith("ar");
const TEXT = AR ? {
  title: "اختبار التحذيرات",
  help: "اضغط اختبارًا لترى التحذير الذي سيظهر لفريقك، بإعدادات مساحة عملك.",
  safe: "لا تحذير هنا: أيقونة حارس المواقع تصبح خضراء لهذا الموقع.",
  caution: "لا نافذة تحذير هنا: تصبح الأيقونة صفراء، والأسباب في قائمة حارس المواقع.",
  inactive: "فعّل حارس المواقع لترى إعدادات شركتك في التحذير. تظهر الآن الإعدادات الافتراضية.",
  custom: "يظهر التحذير بإعدادات مساحة عملك.",
} : {
  title: "Test warnings",
  help: "Click a test to see the warning your team would get, with your workspace's settings.",
  safe: "No warning here: the Site Guard icon turns green for this site.",
  caution: "No popup here: the icon turns yellow, and the reasons are in the Site Guard menu.",
  inactive: "Activate Site Guard to see your company's settings on the warning. The standard warning is shown for now.",
  custom: "The warning uses your workspace's settings.",
};
const LABELS = AR ? { safe: "يبدو آمنًا", caution: "انتبه", warning: "مشبوه", danger: "خطير" }
  : { safe: "Looks safe", caution: "Be careful", warning: "Suspicious", danger: "Dangerous" };
const REASONS = AR ? {
  own: (target) => `هذا الموقع ينتحل عنوان شركتك (${target}).`,
  brand: (target) => `يستخدم هذا الموقع اسم ${target} لكنه ليس موقعه الحقيقي.`,
  ip: "العنوان رقم مجرد (عنوان IP) بدل اسم.",
  bait: "يستخدم العنوان كلمات شائعة في صفحات الدخول المزيّفة.",
  http: "الاتصال غير مشفّر (بدون HTTPS). لا تكتب كلمات مرور أو بيانات بطاقة.",
} : {
  own: (target) => `This site imitates your company's address (${target}).`,
  brand: (target) => `This site uses the name ${target} but is not its real website.`,
  ip: "The address is a bare number (IP address) instead of a name.",
  bait: "The address uses words often seen in fake login pages.",
  http: "The connection is not encrypted (no HTTPS). Do not type passwords or card details.",
};

// A believable lookalike of the company's own domain: najd-trading.example becomes najd-tradlng.example.
function lookalike(domain) {
  const [name, ...rest] = domain.split(".");
  for (const [from, to] of [["i", "l"], ["o", "0"], ["m", "rn"], ["l", "1"], ["e", "3"]]) {
    if (name.includes(from)) return [name.replace(from, to), ...rest].join(".");
  }
  return [`${name}-login`, ...rest].join(".");
}

function cases(domain) {
  return [
    { label: "Your company's site", arabic: "موقع شركتك", level: "safe", host: domain, reasons: [] },
    { label: "Site without HTTPS", arabic: "موقع بلا HTTPS", level: "caution", host: "plain-http.example", reasons: [REASONS.http] },
    { label: "Bare IP address", arabic: "عنوان IP مباشر", level: "warning", host: "185.12.4.9", reasons: [REASONS.ip, REASONS.http] },
    { label: "Fake login page", arabic: "صفحة دخول مزيّفة", level: "warning", host: "secure-login-update.example", reasons: [REASONS.bait] },
    { label: "Brand lookalike", arabic: "نطاق ينتحل علامة تجارية", level: "danger", host: "paypal-login.example", reasons: [REASONS.brand("paypal")] },
    { label: "Lookalike of your company", arabic: "نطاق ينتحل شركتك", level: "danger", host: lookalike(domain), reasons: [REASONS.own(domain)] },
  ];
}

document.documentElement.lang = AR ? "ar" : "en";
document.documentElement.dir = AR ? "rtl" : "ltr";
document.title = TEXT.title;
document.getElementById("test-title").textContent = TEXT.title;
document.getElementById("test-help").textContent = TEXT.help;

const list = document.getElementById("test-cases");
const statusMessage = document.getElementById("test-status");
let policy = {};

function render() {
  const domain = policy.sample_domain || "najd-trading.example";
  list.replaceChildren();
  for (const sample of cases(domain)) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.level = sample.level;
    button.textContent = AR ? sample.arabic : sample.label;
    const address = document.createElement("small");
    address.dir = "ltr";
    address.textContent = sample.host;
    button.append(address);
    button.addEventListener("click", () => {
      if (sample.level === "safe" || sample.level === "caution") {
        document.getElementById("hisn-site-guard")?.remove();
        statusMessage.textContent = TEXT[sample.level];
        return;
      }
      statusMessage.textContent = "";
      const verdict = { level: sample.level, label: LABELS[sample.level], host: sample.host,
                        reasons: sample.reasons.map((text) => ({ text })) };
      showHisnWarning(verdict, { policy, preview: true });
    });
    list.append(button);
  }
}

async function load() {
  const s = await chrome.storage.local.get(["token", "expiresAt", "policy"]);
  const active = Boolean(s.token) && Date.parse(s.expiresAt || 0) > Date.now();
  policy = (active && s.policy) || {};
  document.getElementById("test-note").textContent = !active ? TEXT.inactive : (policy.company ? TEXT.custom : "");
  render();
}

load();
// Fetch the latest settings once; the page redraws if they changed since the last site check.
chrome.runtime.sendMessage({ type: "hisn-sync" }).catch(() => {});
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && (changes.policy || changes.token)) load();
});
