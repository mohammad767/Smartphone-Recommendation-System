from datetime import timedelta

from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.utils import timezone

from .models import PriceCheck, PriceHistory, Smartphone, VariantOffer
from apps.recommendation.scoring import performance_score


def catalog():
    """Use one query for the last recorded price and the independent lookup status."""
    latest = PriceHistory.objects.filter(smartphone=OuterRef("pk")).order_by(
        "-created_at", "-pk"
    )
    phones = Smartphone.objects.select_related(
        "brand", "chipset", "price_check"
    ).annotate(
        last_id=Subquery(latest.values("pk")[:1]),
        latest_price=Subquery(latest.values("price")[:1]),
        source_url=Subquery(latest.values("source_url")[:1]),
        priced_at=Subquery(latest.values("created_at")[:1]),
    )
    return phones


def fresh_offers():
    return VariantOffer.objects.filter(
        checked_at__gte=timezone.now() - timedelta(hours=24)
    ).order_by("price", "-variant__ram_gb", "-variant__storage_gb", "source")


def available_phones(
    min_price=None, max_price=None, *, base=None, min_ram=0, min_storage=0
):
    """Select the cheapest verified configuration inside the requested budget."""

    offers = fresh_offers().filter(
        variant__smartphone=OuterRef("pk"),
        variant__ram_gb__gte=min_ram,
        variant__storage_gb__gte=min_storage,
    )
    primary = Q(
        ram_gb__gte=min_ram,
        storage_gb__gte=min_storage,
        price_check__status=PriceCheck.Status.AVAILABLE,
        price_check__checked_at__gte=timezone.now() - timedelta(hours=24),
        price_check__verified_price_id=F("last_id"),
    )
    if min_price is not None:
        offers = offers.filter(price__gte=min_price)
        primary &= Q(latest_price__gte=min_price)
    if max_price is not None:
        offers = offers.filter(price__lte=max_price)
        primary &= Q(latest_price__lte=max_price)
    fields = (
        "price",
        "source",
        "source_url",
        "checked_at",
        "variant__ram_gb",
        "variant__storage_gb",
    )
    query = (
        (catalog() if base is None else base)
        .annotate(
            primary_ok=primary,
            **{
                "offer_" + field.split("__")[-1]: Subquery(offers.values(field)[:1])
                for field in fields
            }
        )
        .filter(Q(primary_ok=True) | Exists(offers))
    )
    for phone in query:
        if not phone.primary_ok or (
            phone.offer_price and phone.offer_price < phone.latest_price
        ):
            phone.ram_gb = phone.offer_ram_gb
            phone.storage_gb = phone.offer_storage_gb
            phone.latest_price = phone.offer_price
            phone.source_url = phone.offer_source_url
            phone.priced_at = phone.offer_checked_at
            phone.selected_check = PriceCheck(
                source=phone.offer_source,
                status=PriceCheck.Status.AVAILABLE,
                checked_at=phone.priced_at,
            )
            phone.performance_score = performance_score(phone)
        yield phone
