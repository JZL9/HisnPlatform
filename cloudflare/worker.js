import { DurableObject } from "cloudflare:workers";

const IDLE_MS = 90_000;
const REQUIRED_SECRETS = ["DATABASE_URL", "DJANGO_SECRET_KEY", "CREDENTIALS_ENCRYPTION_KEY", "EMAIL_HOST_PASSWORD"];
const SETTINGS = [
  "HISN_ENV", "DJANGO_DEBUG", "DJANGO_ALLOWED_HOSTS", "DJANGO_CSRF_TRUSTED_ORIGINS",
  "DJANGO_USE_X_FORWARDED_HOST", "HISN_TRUSTED_PROXY_IPS", "HISN_TRUSTED_PROXY_HEADER", "HISN_SITE_URL", "DJANGO_ADMIN_URL", "WEB_CONCURRENCY",
  "POSTGRES_CONN_MAX_AGE", "EMAIL_BACKEND", "EMAIL_HOST", "EMAIL_PORT", "EMAIL_HOST_USER",
  "EMAIL_USE_SSL", "EMAIL_USE_TLS", "DEFAULT_FROM_EMAIL", ...REQUIRED_SECRETS,
  "HISN_HOSTED_DEMO_URL", "HISN_FLAGS_ON", "HISN_FLAGS_OFF",
  "MOYASAR_ENVIRONMENT", "MOYASAR_PUBLISHABLE_KEY", "MOYASAR_SECRET_KEY", "MOYASAR_WEBHOOK_SECRET",
  "MOYASAR_PLAN_ESSENTIAL_ID", "MOYASAR_PLAN_BUSINESS_ID", "MOYASAR_MERCHANT_NAME",
  "MOYASAR_TERMS_VERSION", "MOYASAR_TAX_NOTE", "MOYASAR_PAYOUT_SOURCE_ID", "MOYASAR_PAYOUT_PURPOSE",
  "DEEPSEEK_ENABLED", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BUDGET_USD",
  "DEEPSEEK_MAX_OUTPUT_TOKENS", "PENTEST_ENGINE", "ZAP_MAX_MINUTES",
  "HISN_SECURITY_CONTACT", "HISN_CONTACT_INBOX",
];

export class HisnContainer extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    if (ctx.container?.running) {
      void ctx.blockConcurrencyWhile(() => ctx.container.setInactivityTimeout(IDLE_MS));
    }
  }

  environment() {
    for (const name of REQUIRED_SECRETS) {
      if (!this.env[name]) throw new Error(`Missing required secret: ${name}`);
    }
    return Object.fromEntries(SETTINGS.filter((key) => this.env[key] !== undefined).map((key) => [key, this.env[key]]));
  }

  async ready() {
    this.starting ??= this.startAndWait().finally(() => { this.starting = undefined; });
    await this.starting;
  }

  async startAndWait() {
    const container = this.ctx.container;
    // A container keeps the image and settings it started with, and the job cron keeps it
    // from ever going idle, so replace it once after each new deploy.
    const version = this.env.CF_VERSION_METADATA?.id;
    const newVersion = Boolean(version) && (await this.ctx.storage.get("containerVersion")) !== version;
    if (container.running && newVersion) {
      const exited = container.monitor().catch(() => {});
      await container.destroy();
      await Promise.race([exited, scheduler.wait(30_000)]);
    }
    if (!container.running) {
      container.start(this.startOptions(container, { newVersion }));
      if (version) await this.ctx.storage.put("containerVersion", version);
    }
    await container.setInactivityTimeout(IDLE_MS);
    const port = container.getTcpPort(8000);
    for (let attempt = 0; attempt < 120; attempt++) {
      try {
        const response = await port.fetch("http://container/healthz/", {
          headers: { "X-Forwarded-Host": new URL(this.env.HISN_SITE_URL).host, "X-Forwarded-Proto": "https" },
          signal: AbortSignal.timeout(2000),
        });
        const ok = response.ok;
        await response.body?.cancel();
        if (ok) return;
      } catch (_) { /* The container may still be starting. */ }
      await scheduler.wait(1000);
    }
    throw new Error("HISN container did not become healthy");
  }

  startOptions(container) {
    return { image: container.images.base, instance: "basic", enableInternet: true, env: this.environment() };
  }

  async fetch(request) {
    await this.ready();
    const original = new URL(request.url);
    const target = new URL(request.url);
    target.protocol = "http:";
    target.host = "container";
    const forwarded = new Request(target, request);
    forwarded.headers.delete("host");
    forwarded.headers.set("X-Forwarded-Host", original.host);
    forwarded.headers.set("X-Forwarded-Proto", "https");
    // Django trusts X-Real-IP from this Worker only; always overwrite what the visitor sent.
    const visitor = request.headers.get("CF-Connecting-IP");
    if (visitor) forwarded.headers.set("X-Real-IP", visitor);
    else forwarded.headers.delete("X-Real-IP");
    return this.ctx.container.getTcpPort(8000).fetch(forwarded);
  }

  async runJobs() {
    this.jobs ??= this.runJobsOnce().finally(() => { this.jobs = undefined; });
    return this.jobs;
  }

  async runJobsOnce() {
    await this.ready();
    const process = await this.ctx.container.exec(["python", "manage.py", "run_jobs_once"], {
      cwd: "/app", env: this.environment(),
    });
    const result = await process.output();
    if (result.exitCode !== 0) {
      throw new Error(`Background job batch failed with exit code ${result.exitCode}`);
    }
  }
}

export default {
  fetch(request, env) {
    return env.HISN.getByName("production").fetch(request);
  },
  async scheduled(_controller, env) {
    await env.HISN.getByName("production").runJobs();
  },
};
