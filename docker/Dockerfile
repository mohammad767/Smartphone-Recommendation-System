FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -f /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=1000:1000 . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]