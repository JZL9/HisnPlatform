import { HisnContainer } from "./worker.js";

export class HisnDemoContainer extends HisnContainer {
  environment() {
    const { DATABASE_URL, DJANGO_SECRET_KEY, CREDENTIALS_ENCRYPTION_KEY, HISN_SITE_URL } = this.env;
    if (!DATABASE_URL || !DJANGO_SECRET_KEY || !CREDENTIALS_ENCRYPTION_KEY) {
      throw new Error("Demo database, Django signing, and credential encryption secrets are required");
    }
    return {
      DATABASE_URL,
      DJANGO_SECRET_KEY,
      CREDENTIALS_ENCRYPTION_KEY,
      HISN_SITE_URL,
      HISN_ENV: "staging",
      HISN_DEMO_MODE: "true",
      HISN_JOBS_RUN_INLINE: "true",
      HISN_CACHE: "database",
      HISN_FLAGS_ON: "landing_v2,extension,marketplace",
      HISN_FLAGS_OFF: "staff_console",
      DJANGO_DEBUG: "false",
      DJANGO_ALLOWED_HOSTS: new URL(HISN_SITE_URL).host,
      DJANGO_CSRF_TRUSTED_ORIGINS: HISN_SITE_URL,
      DJANGO_USE_X_FORWARDED_HOST: "true",
      DJANGO_ADMIN_URL: "demo-admin/",
      EMAIL_BACKEND: "django.core.mail.backends.dummy.EmailBackend",
      POSTGRES_CONN_MAX_AGE: "0",
    };
  }

  // The first start after a deploy resets the demo, so its story matches the deployed code.
  startOptions(container, { newVersion = false } = {}) {
    return {
      ...super.startOptions(container),
      entrypoint: ["/bin/sh", "-ec", [
        "cd /app",
        "python manage.py migrate --noinput",
        "python manage.py createcachetable",
        newVersion ? "python manage.py seed_demo" : "python manage.py seed_demo --if-empty",
        "exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --access-logfile -",
      ].join("\n")],
    };
  }
}

export default {
  fetch(request, env) {
    const url = new URL(request.url);
    const { pathname } = url;
    if (pathname === "/accounts/login/" && request.method === "GET") {
      return Response.redirect(new URL("/demo/", request.url), 302);
    }
    if (
      (pathname.startsWith("/accounts/") && pathname !== "/accounts/logout/") ||
      pathname.startsWith("/staff/") || pathname.startsWith("/demo-admin/") ||
      pathname.startsWith("/hooks/")
    ) return new Response("Unavailable in the demo", { status: 404 });
    if (!env.DATABASE_URL || !env.DJANGO_SECRET_KEY || !env.CREDENTIALS_ENCRYPTION_KEY) {
      return new Response("Demo setup is in progress", { status: 503 });
    }
    if (pathname === "/") {
      url.pathname = "/demo/";
      request = new Request(url, request);
    }
    return env.HISN_DEMO.getByName("demo").fetch(request);
  },
};
