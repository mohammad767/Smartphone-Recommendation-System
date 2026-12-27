from datetime import timedelta

from django.db.models import Exists, OuterRef, Q, Subquery
from django.db.models.functions import JSONObject
from django.utils import timezone

from .scoring import performance_score
from apps.smartphones.models import PriceCheck, Smartphone, SyncRun, VariantOffer
from apps.smartphones.catalog import (
    catalog,
    available_phones,
    phone_details,
    latest_history,
    verified_catalog,
)


def filter_by_price(preference, *, available_only=False):
    min_price = preference.min_price
    max_price = preference.max_price
    if available_only:
        return available_phones(min_price, max_price)
    smartphones = catalog().filter(latest_price__isnull=False)

    if min_price is not None:
        smartphones = smartphones.filter(latest_price__gte=min_price)

    if max_price is not None:
        smartphones = smartphones.filter(latest_price__lte=max_price)

    return smartphones


def empty_market_hint(preference):
    """Explain a verified search without ever substituting historical prices."""
    if preference.min_price or preference.max_price:
        # Reuse the same 24-hour checks and variant selection as the actual list.
        floor = min((p.latest_price for p in available_phones()), default=None)
        if floor is not None:
            return {"reason": "budget", "lowest_price": floor}
    return {
        "reason": "no_fresh_prices" if Smartphone.objects.exists() else "empty_catalog",
        "lowest_price": None,
    }


def market_refresh_running():
    # Only the newest run can own the sync lock. Ignore abandoned worker records.
    latest = SyncRun.objects.order_by("-pk").first()
    return bool(
        latest
        and latest.status == "running"
        and not latest.finished_at
        and latest.started_at >= timezone.now() - timedelta(hours=1)
    )


def unpriced_phones(preference):
    """Exclude every priced model, even if its cheapest offer exceeds the cap."""
    phones = (
        phone_details()
        .exclude(pk__in=verified_catalog().values("pk"))
        .exclude(price_check__status=PriceCheck.Status.OUT_OF_STOCK)
    )
    if not preference.min_price and not preference.max_price:
        yield from phones
        return

    # Recent expired quotes can veto an implausible suggestion. Never use sample
    # prices, surface old amounts, or treat a previous match as proof of budget.
    since = timezone.now() - timedelta(days=7)
    offers = VariantOffer.objects.filter(
        variant__smartphone=OuterRef("pk"), checked_at__gte=since
    )
    primary = Q(
        price_check__status=PriceCheck.Status.AVAILABLE,
        price_check__verified_price_id=Subquery(latest_history().values("pk")[:1]),
        price_check__checked_at__gte=since,
    )
    possible = primary
    matching = offers
    for lookup, bound in (("gte", preference.min_price), ("lte", preference.max_price)):
        if bound is not None:
            matching = matching.filter(**{"price__" + lookup: bound})
            possible &= Q(**{"price_check__verified_price__price__" + lookup: bound})
    variant = (
        matching.order_by("-checked_at", "pk")
        .annotate(
            memory=JSONObject(ram="variant__ram_gb", storage="variant__storage_gb")
        )
        .values("memory")[:1]
    )
    for phone in phones.annotate(
        recent_primary=primary,
        primary_in_range=possible,
        recent_offer=Exists(offers),
        matching_memory=Subquery(variant),
    ):
        if phone.primary_in_range or phone.matching_memory:
            phone.previous_budget_match = True
            if not phone.primary_in_range:
                phone.ram_gb = phone.matching_memory["ram"]
                phone.storage_gb = phone.matching_memory["storage"]
                phone.performance_score = performance_score(phone)
        elif phone.recent_primary or phone.recent_offer:
            continue
        yield phone
