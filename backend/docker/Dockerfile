FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-runtime.txt .
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi && \
    pip install --no-cache-dir -r requirements-runtime.txt && pip check

FROM runtime AS release
COPY apps ./apps
COPY config ./config
COPY manage.py .
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput --verbosity 0 && \
    chmod -R a+rX /app && mkdir /app/media && chown 1000:1000 /app/media
ENV DJANGO_SETTINGS_MODULE=config.production
USER 1000:1000
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--workers=2", "--timeout=45", "--preload"]

FROM runtime AS development
COPY requirements-dev.txt .
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi && \
    pip install --no-cache-dir -r requirements-dev.txt && pip check
COPY --chown=1000:1000 . .
EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
