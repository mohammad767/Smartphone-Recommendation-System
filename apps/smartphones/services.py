from contextlib import contextmanager

from django.db import connection, transaction
from django.utils import timezone
from requests import RequestException

from . import digikala, zoomit
from .models import PriceCheck, PriceHistory, Smartphone


@contextmanager
def sync_lock():
    """Serialize manual and scheduled writes without holding a transaction over HTTP."""
    # PostgreSQL releases this session lock even if the worker disconnects.
    lock_id = 0x5052494345
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [lock_id])
        acquired = cursor.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [lock_id])


@transaction.atomic
def record_check(phone, source, status, *, amount=None, url=None):
    current = (
        Smartphone.objects.select_for_update().select_related("brand").get(pk=phone.pk)
    )
    if current.brand.name != phone.brand.name or any(
        getattr(current, f) != getattr(phone, f)
        for f in ("digikala_id", "name", "brand_id", "storage_gb", "ram_gb")
    ):
        raise ValueError("Catalog changed during lookup")

    result = status
    price = None
    if status == PriceCheck.Status.AVAILABLE:
        price = current.price_history.order_by("-created_at", "-pk").first()
        if price and price.price == amount and price.source_url == url:
            result = "unchanged"
        else:
            price = PriceHistory.objects.create(
                smartphone=current, price=amount, source_url=url
            )
            result = "saved"
    PriceCheck.objects.update_or_create(
        smartphone=current,
        defaults={
            "source": source,
            "status": status,
            "checked_at": timezone.now(),
            "verified_price": price,
        },
    )
    return result


def check_price(phone, source, *, apply):
    try:
        if source == "zoomit":
            amount = zoomit.quote(phone)
            url = zoomit.url(phone)
        else:
            amount = digikala.quote(phone)
            url = f"https://www.digikala.com/product/dkp-{phone.digikala_id}/"
    except zoomit.Unavailable as exc:
        status = (
            PriceCheck.Status.OUT_OF_STOCK
            if isinstance(exc, zoomit.OutOfStock)
            else PriceCheck.Status.UNMATCHED
        )
        if apply:
            record_check(phone, source, status)
        return f"skipped ({exc})"
    except (RequestException, ValueError):
        if apply:
            record_check(phone, source, PriceCheck.Status.ERROR)
        raise

    result = "preview"
    if apply:
        result = record_check(
            phone, source, PriceCheck.Status.AVAILABLE, amount=amount, url=url
        )
    return f"{amount} toman ({result})"
