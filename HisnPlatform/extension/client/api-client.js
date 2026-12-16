const SERVER = self.HISN_CONFIG.server;

async function api(path, body, token) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(SERVER + "/api/extension/" + path + "/", {
    method: "POST", headers, body: JSON.stringify({ ...body, lang: navigator.language }),
    credentials: "omit", cache: "no-store",
  });
  const data = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, data };
}
