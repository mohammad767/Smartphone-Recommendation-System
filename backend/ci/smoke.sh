#!/usr/bin/env bash
# Linux CI runner with isolated PostgreSQL and Redis on loopback.
set -euo pipefail
image="${1:?Provide a release image tag}"
flags=(--network host -e DJANGO_SECRET_KEY -e DJANGO_ALLOWED_HOSTS -e DJANGO_DEBUG=0
       -e AUTH_REDIS_URL -e CATALOG_REDIS_URL -e DB_HOST -e DB_PORT -e DB_USER -e DB_NAME -e DB_PASSWORD)
# Test the opt-in strict HTTPS configuration without enabling preload in the deployed image.
docker run --rm "${flags[@]}" -e DJANGO_HSTS_PRELOAD=1 "$image" python manage.py check --deploy --fail-level WARNING
container=$(docker run -d "${flags[@]}" -e DJANGO_TRUST_PROXY=1 "$image" gunicorn config.wsgi:application --bind 127.0.0.1:18083 --preload)
trap 'docker stop --time 5 "$container" >/dev/null; docker rm "$container" >/dev/null' EXIT
for attempt in {1..20}; do
  if curl --silent --fail -H 'X-Forwarded-Proto: https' http://127.0.0.1:18083/health/ready/ | grep -q '"ready"'; then
    curl -fsS -H 'X-Forwarded-Proto: https' http://127.0.0.1:18083/static/admin/css/base.css -o /dev/null
    curl -fsS -H 'X-Forwarded-Proto: https' http://127.0.0.1:18083/api/smartphones/ -o /dev/null
    exit 0
  fi
  sleep 1
done
docker logs "$container"
exit 1
