FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Create non-root runtime user for container security
RUN groupadd --system appgroup && useradd --system --gid appgroup --home /app appuser

COPY requirements.txt requirements-prod.txt ./
RUN pip install --upgrade pip && pip install -r requirements-prod.txt

COPY --chown=appuser:appgroup . .

# Production settings are needed here: they build the hashed manifest that WhiteNoise requires.
# The key only satisfies settings validation at build time and is not kept in the image.
RUN DJANGO_SETTINGS_MODULE=config.settings.production \
    DJANGO_SECRET_KEY="build-only-$(python -c 'import secrets; print(secrets.token_urlsafe(60))')" \
    DJANGO_ALLOWED_HOSTS=localhost \
    python manage.py collectstatic --noinput \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "docker/healthcheck.py"]

CMD ["sh", "-c", "python manage.py migrate && python manage.py sync_roles && python manage.py runserver 0.0.0.0:8000"]
