const HISN_TEST_PATH = "/app/extension/test-site/";
const HISN_SERVER_URL = new URL(self.HISN_CONFIG.server);
const HISN_LOCAL_TESTS = HISN_SERVER_URL.protocol === "http:" &&
  ["localhost", "127.0.0.1"].includes(HISN_SERVER_URL.hostname);

function localTestOrigin(url) {
  if (!HISN_LOCAL_TESTS || url.protocol !== "http:" || url.port !== HISN_SERVER_URL.port ||
      url.pathname !== HISN_TEST_PATH || !["localhost", "127.0.0.1"].includes(url.hostname)) return null;

  // The reserved demo domain has no DNS record. Check its exact origin from the localhost fixture.
  if (url.hostname === "localhost" && url.search === "?case=demo-domain") return "http://najd-trading.example";
  return url.search ? null : url.origin;
}

function checkOrigin(url) {
  try {
    const parsed = new URL(url);
    if (!["http:", "https:"].includes(parsed.protocol)) return null;
    return localTestOrigin(parsed) || (parsed.origin === HISN_SERVER_URL.origin ? null : parsed.origin);
  } catch (error) {
    return null;
  }
}
