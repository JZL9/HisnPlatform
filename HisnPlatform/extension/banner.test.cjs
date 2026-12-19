const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

// Just enough of the DOM for banner.js: elements that hold children, attributes and click listeners.
class FakeElement {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.listeners = {};
    this.attributes = {};
    this.classList = { add: (name) => { this.className = [this.className, name].filter(Boolean).join(" "); } };
    this.parent = null;
    this.style = { props: {}, setProperty(name, value) { this.props[name] = value; } };
  }

  attachShadow() {
    this.shadow = new FakeElement("#shadow-root");
    return this.shadow;
  }

  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(type, listener) { this.listeners[type] = listener; }
  focus() {}
  get childElementCount() { return this.children.length; }

  append(...nodes) {
    for (const node of nodes) {
      node.parent = this;
      this.children.push(node);
    }
  }

  remove() {
    if (this.parent) this.parent.children = this.parent.children.filter((child) => child !== this);
    this.parent = null;
  }

  find(test) {
    for (const child of [...this.children, ...(this.shadow ? [this.shadow] : [])]) {
      if (test(child)) return child;
      const found = child.find(test);
      if (found) return found;
    }
    return null;
  }
}

function page(href) {
  const root = new FakeElement("html");
  const body = new FakeElement("body");
  root.append(body);
  let onMessage;
  const keyListeners = new Set();
  const location = { href };
  const context = vm.createContext({
    navigator: { language: "en" },
    history: { length: 2, back() {} },
    location,
    document: {
      documentElement: root,
      body,
      addEventListener: (type, listener) => keyListeners.add(listener),
      removeEventListener: (type, listener) => keyListeners.delete(listener),
      createElement: (tag) => new FakeElement(tag),
      createElementNS: (namespace, tag) => new FakeElement(tag),
      getElementById: (id) => root.find((element) => element.id === id),
    },
    chrome: { runtime: { onMessage: { addListener: (callback) => { onMessage = callback; } } } },
  });
  vm.runInContext(readFileSync(join(__dirname, "client", "banner.js"), "utf8"), context);
  const verdict = { level: "danger", label: "Dangerous", host: "bad.example", reasons: [{ text: "Imitates a bank." }] };
  return {
    location, body, keyListeners,
    banner: () => root.find((element) => element.id === "hisn-site-guard"),
    send: (policy, level = "danger") => onMessage({ type: "hisn-verdict", url: location.href, verdict: { ...verdict, level }, policy }),
    preview: (policy) => vm.runInContext("showHisnWarning", context)(verdict, { policy, preview: true }),
  };
}

const byClass = (element, name) => element.find((child) => String(child.className).split(" ").includes(name));
const texts = (element) => [element.textContent, ...element.children.flatMap(texts), ...(element.shadow ? texts(element.shadow) : [])]
  .filter(Boolean);

const POLICY = {
  company: "Najd Trading", accent: "#f5d90a", message: "Call IT on 1234 before you sign in anywhere.",
  report: { kind: "email", address: "it@najd-trading.example" }, block_dangerous: false,
};

test("a dismissed warning stays dismissed when the URL changes without a new page", () => {
  const tab = page("https://bad.example/");
  tab.send();
  const banner = tab.banner();
  assert.ok(banner);

  banner.find((element) => element.className === "stay").listeners.click();
  assert.equal(tab.banner(), null);

  tab.location.href = "https://bad.example/#details";
  tab.send();
  tab.location.href = "https://bad.example/account";
  tab.send();
  assert.equal(tab.banner(), null);
});

test("an open warning is not shown twice", () => {
  const tab = page("https://bad.example/");
  tab.send();
  tab.location.href = "https://bad.example/#details";
  tab.send();
  assert.equal(tab.banner().parent.children.filter((child) => child.id === "hisn-site-guard").length, 1);
});

test("the workspace's branding, message and Report to IT button appear on the warning", () => {
  const tab = page("https://bad.example/");
  tab.send(POLICY);
  const banner = tab.banner();
  const card = byClass(banner, "card");
  assert.equal(byClass(banner, "mark").textContent, "N");
  assert.ok(texts(banner).includes("Najd Trading"));
  assert.ok(texts(banner).includes("Call IT on 1234 before you sign in anywhere."));
  assert.equal(card.style.props["--brand"], "#f5d90a");
  assert.equal(card.style.props["--brand-ink"], "#14201c"); // Dark text on a light accent.
  const report = byClass(banner, "report");
  assert.match(report.href, /^mailto:it@najd-trading\.example\?subject=Suspicious%20website%3A%20bad\.example/);
  assert.ok(byClass(banner, "stay"));
});

test("only email and https report targets become links", () => {
  for (const report of [{ kind: "url", address: "javascript:alert(1)" }, { kind: "email", address: "a@b?x=@c" }]) {
    const tab = page("https://bad.example/");
    tab.send({ ...POLICY, report });
    assert.equal(byClass(tab.banner(), "report"), null);
  }
});

test("blocking covers dangerous sites with no way to continue, but not suspicious ones", () => {
  const tab = page("https://bad.example/");
  tab.send({ ...POLICY, block_dangerous: true });
  const banner = tab.banner();
  assert.ok(byClass(banner, "shield"));
  assert.equal(byClass(banner, "stay"), null);
  assert.ok(texts(banner).includes("Najd Trading blocks this site to protect you."));
  assert.equal(tab.body.inert, true);

  const suspicious = page("https://odd.example/");
  suspicious.send({ ...POLICY, block_dangerous: true }, "warning");
  assert.equal(byClass(suspicious.banner(), "shield"), null);
  assert.ok(byClass(suspicious.banner(), "stay"));
});

test("a preview shows the block but leaves the page usable and closes on any button", () => {
  const tab = page("chrome-extension://id/test-warnings.html");
  tab.preview({ ...POLICY, block_dangerous: true });
  const banner = tab.banner();
  assert.ok(byClass(banner, "shield"));
  assert.ok(texts(banner).includes("Preview"));
  assert.notEqual(tab.body.inert, true);
  byClass(banner, "leave").listeners.click();
  assert.equal(tab.banner(), null);
  assert.equal(tab.keyListeners.size, 0);

  tab.preview(POLICY);
  tab.preview(POLICY);
  assert.equal(tab.banner().parent.children.filter((child) => child.id === "hisn-site-guard").length, 1);
});
