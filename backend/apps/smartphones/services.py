from contextlib import contextmanager

from django.db import connection, transaction
from django.utils import timezone
from requests import RequestException

from .price_http import AccessLimited
from .tracking import observe
from .quality import accept, plausible
from .merchants import SOURCES
from . import digikala, zoomit
from .models import PriceCheck, PriceHistory, Smartphone, VariantOffer


@contextmanager
def sync_lock(lock_id=0x5052494345):
    """Serialize manual and scheduled writes without holding a transaction over HTTP."""
    # PostgreSQL releases this session lock even if the worker disconnects.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [lock_id])
        acquired = cursor.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [lock_id])


def locked_phone(phone):
    current = (
        Smartphone.objects.select_for_update().select_related("brand").get(pk=phone.pk)
    )
    if current.brand.name != phone.brand.name or any(
        getattr(current, f) != getattr(phone, f)
        for f in (
            "zoomit_slug",
            "digikala_id",
            "name",
            "brand_id",
            "storage_gb",
            "ram_gb",
        )
    ):
        raise ValueError("Catalog changed during lookup")

    return current


@transaction.atomic
def record_check(
    phone, source, status, *, amount=None, url=None, variants=None, reason=""
):
    current = locked_phone(phone)
    primary_key = (current.ram_gb, current.storage_gb)
    sellers = getattr(variants, "sellers", {})
    peers = {}
    for (ram, storage, provider), (price, link, checked) in sellers.items():
        peers.setdefault((ram, storage), []).append(price)
    rejected = 0
    received = 0
    if reason == "source_unavailable":
        # A failed request provides no new stock evidence. Preserve the previous
        # verification and its original expiry. SyncRun still records the failure.
        if PriceCheck.objects.filter(
            smartphone=current,
            status__in=(PriceCheck.Status.AVAILABLE, PriceCheck.Status.OUT_OF_STOCK),
        ).exists():
            return "previous verification retained"
    elif source == "zoomit":
        VariantOffer.objects.filter(
            variant__smartphone=current, source__in=["zoomit", *SOURCES]
        ).delete()
        known = {}
        for key, value in (variants or {}).items():
            ram, storage = key
            variant, _ = current.variants.get_or_create(ram_gb=ram, storage_gb=storage)
            known[key] = variant
            if value is not None and key != primary_key:
                if not accept(variant, source, value, peers.get(key, ())):
                    rejected += 1
                    continue
                observe(variant, source, value, url)
                VariantOffer.objects.create(
                    variant=variant,
                    source=source,
                    source_url=url,
                    price=value,
                    checked_at=timezone.now(),
                )
                received += 1
        for (ram, storage, provider), (value, link, checked) in sellers.items():
            key = (ram, storage)
            variant = known[key]
            if not accept(variant, provider, value, peers[key]):
                rejected += 1
                continue
            observe(variant, provider, value, link)
            VariantOffer.objects.create(
                variant=variant,
                source=provider,
                source_url=link,
                price=value,
                checked_at=checked,
            )
            received += 1

    price = None
    if status == PriceCheck.Status.AVAILABLE:
        primary = current.variants.get(
            ram_gb=current.ram_gb, storage_gb=current.storage_gb
        )
        if not accept(primary, source, amount, peers.get(primary_key, ())):
            status = PriceCheck.Status.UNMATCHED
            reason = "outlier"
            rejected += 1
    result = status
    if status == PriceCheck.Status.AVAILABLE:
        observe(primary, source, amount, url)
        price = current.price_history.order_by("-created_at", "-pk").first()
        if price and price.price == amount and price.source_url == url:
            result = "unchanged"
        else:
            price = PriceHistory.objects.create(
                smartphone=current, price=amount, source_url=url
            )
            result = "saved"
    elif status == PriceCheck.Status.UNMATCHED:
        if rejected and not received:
            reason = "outlier"
        reason = reason or getattr(variants, "reason", "no_match")
        result = reason
    PriceCheck.objects.update_or_create(
        smartphone=current,
        defaults={
            "source": source,
            "status": status,
            "checked_at": timezone.now(),
            "verified_price": price,
            "reason": reason,
        },
    )
    return f"{result}, {received} additional offers, {rejected} rejected"


def check_price(phone, source, *, apply, html=None):
    """Reuse the product page during discovery. Never request it a second time."""
    try:
        if source == "zoomit":
            quote = (
                zoomit.quote(phone)
                if html is None
                else zoomit.parse_variants(phone, html)
            )
            url = zoomit.url(phone)
        else:
            quote = digikala.quote(phone)
            url = f"https://www.digikala.com/product/dkp-{phone.digikala_id}/"
    except zoomit.Unavailable as exc:
        missing = isinstance(exc, zoomit.OutOfStock)
        status = (
            PriceCheck.Status.OUT_OF_STOCK if missing else PriceCheck.Status.UNMATCHED
        )
        if apply:
            record_check(
                phone,
                source,
                status,
                reason="out_of_stock" if missing else "unconfirmed_stock",
            )
        return f"skipped ({exc})"
    except (RequestException, AccessLimited):
        if apply:
            record_check(
                phone, source, PriceCheck.Status.ERROR, reason="source_unavailable"
            )
        raise
    except ValueError:
        if apply:
            record_check(phone, source, PriceCheck.Status.ERROR, reason="lookup_failed")
        raise

    variants = quote if isinstance(quote, dict) else {}
    amount = (
        quote.get((phone.ram_gb, phone.storage_gb))
        if isinstance(quote, dict)
        else quote
    )
    status = (
        PriceCheck.Status.AVAILABLE
        if amount is not None
        else PriceCheck.Status.UNMATCHED
    )
    result = f"preview, {len(getattr(variants,'sellers',{}))} merchant offers"
    if amount is not None and not plausible(amount):
        result += "; outside_bounds"
    if amount is None:
        result += f"; {getattr(variants,'reason','no_match')}"
    if apply:
        result = record_check(
            phone, source, status, amount=amount, url=url, variants=variants
        )
    description = f"{amount} toman" if amount is not None else "primary unmatched"
    return f"{description} ({result})"
