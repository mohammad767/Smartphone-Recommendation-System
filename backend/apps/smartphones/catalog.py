from datetime import timedelta

from django.db.models import Exists, OuterRef, Q, Subquery
from django.db.models.functions import JSONObject
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import PriceCheck, PriceHistory, Smartphone, VariantOffer
from apps.recommendation.scoring import performance_score


def phone_details():
    return Smartphone.objects.select_related("brand", "chipset", "price_check")


def latest_history():
    return PriceHistory.objects.filter(smartphone=OuterRef("pk")).order_by(
        "-created_at", "-pk"
    )


def catalog():
    """Use one query for the last recorded price and the independent lookup status."""
    latest = latest_history()
    phones = phone_details().annotate(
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


def verified_catalog(
    min_price=None,
    max_price=None,
    *,
    base=None,
    min_ram=0,
    min_storage=0,
    exact_ram=None,
    exact_storage=None
):
    """Match the most recent primary verification or a fresh independent offer."""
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
        price_check__verified_price_id=Subquery(latest_history().values("pk")[:1]),
    )
    for field, value in (("ram_gb", exact_ram), ("storage_gb", exact_storage)):
        if value is not None:
            offers = offers.filter(**{"variant__" + field: value})
            primary &= Q(**{field: value})
    if min_price is not None:
        offers = offers.filter(price__gte=min_price)
        primary &= Q(price_check__verified_price__price__gte=min_price)
    if max_price is not None:
        offers = offers.filter(price__lte=max_price)
        primary &= Q(price_check__verified_price__price__lte=max_price)

    # Fetch all fields from a single ordered row, keeping the price, URL and RAM together.
    best = offers.annotate(
        payload=JSONObject(
            price="price",
            source="source",
            url="source_url",
            checked="checked_at",
            ram="variant__ram_gb",
            storage="variant__storage_gb",
        )
    ).values("payload")[:1]
    phones = phone_details() if base is None else base
    return (
        phones.filter(primary | Exists(offers))
        .select_related("price_check__verified_price")
        .annotate(primary_ok=primary, best_offer=Subquery(best))
    )


def available_phones(
    min_price=None,
    max_price=None,
    *,
    base=None,
    min_ram=0,
    min_storage=0,
    exact_ram=None,
    exact_storage=None
):
    """Select the cheapest verified configuration inside the requested budget."""
    for phone in verified_catalog(
        min_price,
        max_price,
        base=base,
        min_ram=min_ram,
        min_storage=min_storage,
        exact_ram=exact_ram,
        exact_storage=exact_storage,
    ):
        offer = phone.best_offer
        price = phone.price_check.verified_price if phone.primary_ok else None
        if price and (not offer or price.price <= offer["price"]):
            phone.latest_price = price.price
            phone.source_url = price.source_url
            phone.priced_at = price.created_at
        else:
            phone.ram_gb = offer["ram"]
            phone.storage_gb = offer["storage"]
            phone.latest_price = offer["price"]
            phone.source_url = offer["url"]
            phone.priced_at = parse_datetime(offer["checked"])
            phone.selected_check = PriceCheck(
                source=offer["source"],
                status=PriceCheck.Status.AVAILABLE,
                checked_at=phone.priced_at,
            )
            phone.performance_score = performance_score(phone)
        yield phone
