"""Small, short-lived shared cache for public catalog responses only."""

import json
from datetime import datetime, timedelta
from functools import lru_cache
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from redis import Redis, RedisError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

VERSION = "phones:v1:generation"


@lru_cache(maxsize=2)
def client(url):
    return Redis.from_url(url, socket_timeout=0.3, socket_connect_timeout=0.3)


def invalidate():
    try:
        client(settings.CATALOG_REDIS_URL).set(VERSION, uuid4().hex)
    except RedisError:
        pass  # Short TTL also bounds staleness during an outage.


def changed(**kwargs):
    if settings.CATALOG_REDIS_URL:
        transaction.on_commit(invalidate)


def public_catalog(filters, build):
    url = settings.CATALOG_REDIS_URL
    if not url or transaction.get_connection().in_atomic_block:
        return Response(build())
    db = client(url)
    try:
        generation = (db.get(VERSION) or b"start").decode()
        key = "phones:v1:" + generation + ":" + json.dumps(filters, sort_keys=True)
        cached = db.get(key)
        if cached is not None:
            return Response(json.loads(cached), headers={"X-Catalog-Cache": "HIT"})
    except (RedisError, ValueError):
        return Response(build())
    data = build()
    ttl = 45
    if filters.get("available_only"):
        cutoff = timezone.now() - timedelta(days=1)
        for row in data["data"]:
            if filters.get("budget_picks"):
                row = row["phone"]
                if not row:
                    continue
            checked = datetime.fromisoformat(
                row["price_check"]["checked_at"].replace("Z", "+00:00")
            )
            ttl = min(ttl, int((checked - cutoff).total_seconds()))
    if ttl > 0:
        try:
            db.setex(key, ttl, JSONRenderer().render(data))
        except RedisError:
            pass
    return Response(data, headers={"X-Catalog-Cache": "MISS"})
