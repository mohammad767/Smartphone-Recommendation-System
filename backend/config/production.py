"""Settings for the release image behind an HTTPS endpoint."""

import os
from django.core.exceptions import ImproperlyConfigured

os.environ["DJANGO_HTTPS_ONLY"] = "1"
from .settings import *  # noqa: E402,F403

if (
    len(SECRET_KEY) < 50
    or len(set(SECRET_KEY)) < 5
    or SECRET_KEY.startswith("django-insecure-")
):
    raise ImproperlyConfigured(
        "Set a random production DJANGO_SECRET_KEY (50+ characters)."
    )
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Specify explicit DJANGO_ALLOWED_HOSTS.")
if not AUTH_REDIS_URL or AUTH_REDIS_URL == CATALOG_REDIS_URL:
    raise ImproperlyConfigured("Set a dedicated AUTH_REDIS_URL for shared rate limits.")
if not all(DATABASES["default"][key] for key in ("HOST", "NAME", "USER", "PASSWORD")):
    raise ImproperlyConfigured("Set explicit production PostgreSQL credentials.")

# Only enable when a trusted proxy overwrites both forwarded headers and direct access is blocked.
if os.getenv("DJANGO_TRUST_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    REST_FRAMEWORK["NUM_PROXIES"] = 1
CSRF_TRUSTED_ORIGINS = os.getenv("FRONTEND_ORIGINS", "").split()
MEDIA_ROOT = BASE_DIR / "media"
MIDDLEWARE.insert(
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
    "whitenoise.middleware.WhiteNoiseMiddleware",
)
DATABASES["default"].update(CONN_MAX_AGE=60, CONN_HEALTH_CHECKS=True)
DATABASES["default"]["OPTIONS"] = {
    "connect_timeout": 5,
    "sslmode": os.getenv("DB_SSLMODE", "prefer"),
}
