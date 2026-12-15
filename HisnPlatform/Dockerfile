FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-core fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY HisnPlatform/ .

# HISN_ENV=production here so collectstatic writes the hashed files and manifest that production
# (CompressedManifestStaticFilesStorage) reads; without it every page fails with "Missing staticfiles manifest entry".
RUN export DJANGO_SECRET_KEY=build-only-placeholder HISN_ENV=production \
    && python manage.py compilemessages --ignore=.venv \
    && python manage.py collectstatic --noinput

RUN useradd --create-home --uid 1000 hisn && chown -R hisn:hisn /app
USER hisn

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD ["python", "config/healthcheck.py"]

# Release steps run before the web server starts. With more than one web container, run them once as a
# separate release job instead (same commands) and start gunicorn alone.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py createcachetable && python manage.py check --deploy --fail-level ERROR && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers ${WEB_CONCURRENCY:-3} --timeout ${GUNICORN_TIMEOUT:-60} --max-requests 1000 --max-requests-jitter 100 --access-logfile - --error-logfile -"]
