"""Log operational metadata without request bodies, tokens, query strings or URLs."""

import json
import logging
from time import monotonic
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import BadRequest, PermissionDenied, SuspiciousOperation
from django.db import connection, DatabaseError, InterfaceError, OperationalError
from django.http import Http404, JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.deprecation import MiddlewareMixin
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from redis import RedisError

logger = logging.getLogger("phones")
API_PATHS = ("/api/", "/auth/", "/user/", "/health/")


def event(name, *, level=logging.INFO, **fields):
    logger.log(level, json.dumps({"event": name, **fields}, separators=(",", ":")))


class RequestLog(MiddlewareMixin):
    def process_request(self, request):
        request.trace_id = uuid4().hex
        request.started_at = monotonic()

    def process_exception(self, request, exception):
        if not request.path_info.startswith(API_PATHS):
            return None
        if isinstance(
            exception, (Http404, PermissionDenied, BadRequest, SuspiciousOperation)
        ):
            return None
        request.error_type = type(exception).__name__
        if isinstance(exception, (OperationalError, InterfaceError, RedisError)):
            return JsonResponse(
                {"detail": "Service temporarily unavailable."}, status=503
            )
        if not settings.DEBUG:
            return JsonResponse({"detail": "Internal server error."}, status=500)
        return None

    def process_response(self, request, response):
        if not hasattr(request, "trace_id"):
            return response
        code = response.status_code
        if request.path_info.startswith(API_PATHS):
            if (
                code >= 400
                and response.get("Content-Type", "").startswith("text/html")
                and not settings.DEBUG
            ):
                # Keep response headers set by other middleware.
                response.content = json.dumps({"detail": response.reason_phrase})
                response["Content-Type"] = "application/json"
                response["Content-Length"] = str(len(response.content))
            if code >= 400 or request.path_info.startswith(
                ("/auth/", "/user/", "/api/recommendations/")
            ):
                add_never_cache_headers(response)
            event(
                "http",
                level=(
                    logging.ERROR
                    if code >= 500
                    else logging.WARNING if code >= 400 else logging.INFO
                ),
                request_id=request.trace_id,
                method=request.method,
                route=getattr(request.resolver_match, "route", None),
                status=code,
                ms=round(1000 * (monotonic() - request.started_at), 1),
                error=getattr(request, "error_type", None),
            )
        response["X-Request-ID"] = request.trace_id
        return response


@never_cache
@require_safe
def live(request):
    return JsonResponse({"status": "ok"})


@never_cache
@require_safe
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        if settings.AUTH_REDIS_URL:
            cache.get("readiness")
    except (DatabaseError, InterfaceError, RedisError) as exc:
        request.error_type = type(exc).__name__
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ready"})
