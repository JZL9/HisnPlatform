const AR = navigator.language.startsWith("ar");
const TEXT = AR ? {
  back: "العودة إلى حارس المواقع",
  title: "اختبار التحذيرات",
  help: "افحص عناوين تجريبية باستخدام مساحة عملك في حصن.",
  checking: "جارٍ الفحص…",
  inactive: "فعّل حارس المواقع في هذا المتصفح لتشغيل الاختبارات.",
  unavailable: "تعذّر إكمال الفحص. تحقق من اتصالك بحصن وحاول مجددًا.",
  limit: "بلغت حد الفحوصات اليومي.",
  noBanner: "لا يظهر شريط تحذير لهذه النتيجة.",
} : {
  back: "Back to Site Guard",
  title: "Test warnings",
  help: "Check sample addresses with your HISN workspace.",
  checking: "Checking…",
  inactive: "Activate Site Guard in this browser to run tests.",
  unavailable: "The check could not finish. Check your connection to HISN and try again.",
  limit: "You’ve reached the daily check limit.",
  noBanner: "No page warning for this verdict.",
};

const CASES = [
  ["http://localhost", "Safe local page", "صفحة محلية آمنة"],
  ["http://najd-trading.example", "Demo company’s domain", "نطاق الشركة التجريبية"],
  ["http://plain-http.test", "Site without HTTPS", "موقع بلا HTTPS"],
  ["http://127.0.0.1", "Bare IP address", "عنوان IP مباشر"],
  ["http://paypal-login.localhost", "Brand lookalike", "نطاق ينتحل علامة تجارية"],
  ["http://najd-tradlng.localhost", "Demo company lookalike", "نطاق ينتحل الشركة التجريبية"],
];

document.documentElement.lang = AR ? "ar" : "en";
document.documentElement.dir = AR ? "rtl" : "ltr";
for (const node of document.querySelectorAll("[data-t]")) node.textContent = TEXT[node.dataset.t];

const cases = document.getElementById("test-cases");
const statusMessage = document.getElementById("test-status");
const result = document.getElementById("test-result");

function renderVerdict(verdict) {
  if (verdict.level === "warning" || verdict.level === "danger") {
    showHisnWarning(verdict, result);
    return;
  }

  const label = document.createElement("div");
  label.className = "pane verdict test-verdict";
  label.dataset.level = verdict.level;
  label.setAttribute("role", "status");
  label.textContent = verdict.label + " · " + verdict.host;
  const reasons = document.createElement("ul");
  reasons.className = "reasons";
  for (const reason of verdict.reasons) {
    const item = document.createElement("li");
    item.textContent = reason.text;
    reasons.append(item);
  }
  const note = document.createElement("p");
  note.className = "test-note";
  note.textContent = TEXT.noBanner;
  result.append(label, reasons, note);
}

async function runTest(url, button) {
  cases.disabled = true;
  statusMessage.textContent = TEXT.checking;
  result.replaceChildren();
  try {
    const { token, expiresAt } = await chrome.storage.local.get(["token", "expiresAt"]);
    if (!token || !(Date.parse(expiresAt) > Date.now())) {
      statusMessage.textContent = TEXT.inactive;
      return;
    }

    const response = await api("check", { url }, token);
    if (!response.ok) {
      statusMessage.textContent = response.data.message ||
        (response.data.error === "daily_limit" ? TEXT.limit : TEXT.unavailable);
      return;
    }
    statusMessage.textContent = "";
    renderVerdict(response.data);
    result.scrollIntoView({ block: "nearest" });
  } catch (error) {
    statusMessage.textContent = TEXT.unavailable;
  } finally {
    cases.disabled = false;
    if (document.activeElement === document.body) button.focus();
  }
}

for (const [url, english, arabic] of CASES) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = AR ? arabic : english;
  const host = document.createElement("small");
  host.dir = "ltr";
  host.textContent = new URL(url).hostname;
  button.append(host);
  button.addEventListener("click", () => runTest(url, button));
  cases.append(button);
}
