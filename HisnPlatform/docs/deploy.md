# Deploying HISN

The steps to put HISN in production and keep it running. It covers the container, settings, first start, routine releases, backups and what to do when something breaks. Evidence for each piece is in `docs/specs/production-readiness.md`.

## What runs

| Process | Command | How many |
| --- | --- | --- |
| Web | the Docker image's default command (release steps, then gunicorn) | 1 or more |
| Worker | `python manage.py run_worker` (jobs, scheduled checks, syncs, reminders, reports) | 1 (more is safe: jobs are claimed with row locks and scheduled work is de-duplicated) |
| Database | PostgreSQL 17 | 1 |

The web container answers `GET /healthz/` with `200 {"status": "ok"}` when it can reach the database and `503` when it cannot. Point the load balancer at it. It needs no cookies and is not redirected to HTTPS.

## Settings

Copy `.env.example` and fill in at least these. `python manage.py check --deploy` names anything missing; the web container refuses to start on an error.

| Setting | Value |
| --- | --- |
| `HISN_ENV` | `production` (turns on the shared database cache and refuses demo mode) |
| `DJANGO_SECRET_KEY` | 50+ random characters, never reused |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | your host names, comma-separated |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://` plus each host name |
| `DJANGO_ADMIN_URL` | a path other than `admin/` (warning `hisn.W004` otherwise) |
| `HISN_SITE_URL` | the public `https://` address, used in emails and invitation links |
| `POSTGRES_*` | database connection |
| `CREDENTIALS_ENCRYPTION_KEY` | a 256-bit AES-GCM key, base64; staff two-factor setup and live provider connections need it (`hisn.W002`) |
| `EMAIL_BACKEND` and `EMAIL_HOST*` | SMTP; with the console backend no email reaches anyone (`hisn.W003`) |
| `HISN_SECURITY_CONTACT` | e.g. `mailto:security@your-domain`; serves `/.well-known/security.txt` (`hisn.W005`) |
| `MOYASAR_*` | live keys and plan IDs once payments are approved |
| `DJANGO_HSTS_SECONDS` | `0` until HTTPS works everywhere, then `31536000` |

Optional: `WEB_CONCURRENCY` (gunicorn workers, default 3), `GUNICORN_TIMEOUT` (default 60), `DJANGO_LOG_LEVEL`, `HISN_CSP_REPORT_ONLY=1` to watch the Content Security Policy without blocking.

For client IPs behind a reverse proxy, set `HISN_TRUSTED_PROXY_IPS` to the comma-separated addresses or networks (for example `172.16.0.0/12`) of the proxies that connect directly to Django. HISN then reads the visitor's address from `CF-Connecting-IP` (sent by Cloudflare, including a Cloudflare Tunnel) or, failing that, `X-Real-IP` (have nginx-style proxies overwrite it on every request). A header from any other peer is ignored. HISN uses that address for sign-in limits, contact-form limits and the pentest signer's audit record.

**Behind Cloudflare.** Without `HISN_TRUSTED_PROXY_IPS`, every visitor appears to come from the Cloudflare edge or the tunnel, so all of them share one rate limit. With `cloudflared` in a container on the same Docker network, trust that network (for example `172.16.0.0/12`); with `cloudflared` on the host, trust `127.0.0.1`. Also set `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` to the public name. Cloudflare closes requests that take longer than 100 seconds; the AI reports load after the page, so they stay within that.

Make the key with:

```
python -c "from integrations.crypto import generate_key; print(generate_key())"
```

Run it from the app folder (or `docker compose run --rm web python -c ...`).

Keep it with the database backups' keys: data saved with it cannot be read without it.

## First start

1. Start the database, then the web container. It runs `migrate`, `createcachetable` and `check --deploy` before gunicorn starts.
2. Start the worker.
3. Create the first Platform Admin. This prints a one-time link valid for 72 hours:

   ```
   python manage.py create_platform_admin --email you@your-domain
   ```

   Open the link, set a password and set up two-factor sign-in. Every other staff member is invited from `/staff/admin/staff/`.
4. Open `/healthz/`, the landing page and `/accounts/signup/` and check that a sign-up email arrives.

## Releases

1. Build the image. The build compiles the Arabic translations; it fails if a translation breaks a placeholder.
2. Back up the database (below).
3. With one web container, deploy it: the release steps run on start. With more than one, run `python manage.py migrate --noinput` and `python manage.py createcachetable` once as a release job, then start web containers with gunicorn alone, so they do not migrate at the same time.
4. Restart the worker on the new image.
5. Check `/healthz/` and the logs for `ERROR`.

Feature flags (`HISN_FLAGS_ON`, `HISN_FLAGS_OFF`) change on restart; no release needed.

## Backups

Take a nightly `pg_dump` and one before every release, and keep them off the server:

```
PGPASSWORD="$POSTGRES_PASSWORD" pg_dump --format=custom --no-owner -h "$POSTGRES_HOST" -U "$POSTGRES_USER" "$POSTGRES_DB" > hisn-$(date +%F).dump
```

Restore into an empty database with `pg_restore --no-owner -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -d "$POSTGRES_DB" hisn-YYYY-MM-DD.dump`, then run `createcachetable`. Test a restore at least once a quarter. Without `CREDENTIALS_ENCRYPTION_KEY` the restored provider credentials and staff two-factor secrets cannot be read.

## When something breaks

| Sign | Check | Then |
| --- | --- | --- |
| `/healthz/` returns 503 | database reachable from the container, `POSTGRES_*` | fix the connection; web recovers by itself |
| Container restarts at start | its log: `check --deploy` errors are printed with an ID | fix the named setting |
| `hisn.E001` | cache table missing | `python manage.py createcachetable` |
| Sign-ups get no email | `hisn.W003`, SMTP logs | set the SMTP settings |
| A page is blank or a button does nothing | browser console for "Content Security Policy" | set `HISN_CSP_REPORT_ONLY=1`, restart, report the blocked address |
| Scheduled checks stopped | worker running, its log | restart the worker |
| Bad release | | deploy the previous image; if its migrations were already applied, restore the pre-release backup |

Logs go to stdout, one line per event: time, level, source and message. Security warnings come from `django.security`; server errors from `django.request`.
