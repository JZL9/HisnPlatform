const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const readClient = (name) => readFileSync(join(__dirname, "client", name), "utf8");
const tick = () => new Promise((resolve) => setImmediate(resolve));

function background() {
  const tab = { id: 1, url: "https://first.example/", status: "complete" };
  const requests = [];
  const messages = [];
  const badges = [];
  const stored = new Map();
  let onUpdated;
  const event = { addListener() {} };
  const context = vm.createContext({
    URL,
    self: { HISN_CONFIG: { server: "https://hisn.example" } },
    importScripts() {
      vm.runInContext(readClient("test-sites.js"), context);
    },
    api(method, data) {
      return new Promise((resolve) => requests.push({ origin: data.url, resolve }));
    },
    chrome: {
      action: {
        setBadgeText: ({ text }) => badges.push(text),
        setBadgeBackgroundColor() {},
      },
      storage: {
        local: { get: async () => ({ token: "test", expiresAt: "2099-01-01" }) },
        session: {
          set: async (values) => Object.entries(values).forEach(([key, value]) => stored.set(key, value)),
          remove: async (key) => stored.delete(key),
        },
      },
      tabs: {
        onUpdated: { addListener: (callback) => { onUpdated = callback; } },
        onActivated: event,
        onRemoved: event,
        get: async () => ({ ...tab }),
        sendMessage: async (id, message) => messages.push(message),
      },
      runtime: { onInstalled: event, onMessage: event },
      alarms: { onAlarm: event },
    },
  });
  vm.runInContext(readClient("background.js"), context);
  return {
    tab, requests, messages, badges, stored,
    update(info, changes) {
      Object.assign(tab, changes);
      onUpdated(tab.id, info, { ...tab });
    },
    check: vm.runInContext("checkTab", context),
  };
}

test("a late verdict cannot replace a newer page's verdict", async () => {
  const worker = background();
  const first = worker.check(worker.tab.id, worker.tab.url);
  await tick();
  worker.tab.url = "https://second.example/";
  const second = worker.check(worker.tab.id, worker.tab.url);
  await tick();
  worker.requests[1].resolve({ ok: true, data: { level: "safe", host: "second.example" } });
  await second;
  worker.requests[0].resolve({ ok: true, data: { level: "danger", host: "first.example" } });
  await first;

  assert.equal(worker.stored.get("tab:1").verdict.host, "second.example");
  assert.deepEqual(worker.badges, [""]);
  assert.deepEqual(worker.messages, []);
});

test("starting navigation clears the badge and discards the pending verdict", async () => {
  const worker = background();
  const check = worker.check(worker.tab.id, worker.tab.url);
  await tick();
  worker.update({ status: "loading" }, { status: "loading" });
  worker.requests[0].resolve({ ok: true, data: { level: "danger", host: "first.example" } });
  await check;

  assert.equal(worker.stored.has("tab:1"), false);
  assert.deepEqual(worker.badges, [""]);
  assert.deepEqual(worker.messages, []);
});

test("a valid warning is addressed to the page that was checked", async () => {
  const worker = background();
  const check = worker.check(worker.tab.id, worker.tab.url);
  await tick();
  worker.requests[0].resolve({ ok: true, data: { level: "danger", host: "first.example" } });
  await check;

  assert.equal(worker.stored.get("tab:1").origin, worker.requests[0].origin);
  assert.deepEqual(worker.badges, ["X"]);
  assert.equal(worker.messages[0].url, worker.tab.url);
});
