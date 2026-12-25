"""Price checks for automatic imports. A rejection must not create history or alerts."""

from datetime import timedelta
from statistics import median

from django.conf import settings
from django.utils import timezone

from .models import PricePoint, PriceRejection


def plausible(value):
    return (
        type(value) is int
        and settings.MIN_PHONE_PRICE <= value <= settings.MAX_PHONE_PRICE
    )


def assess(variant, source, value, peers=()):
    if not plausible(value):
        return "outside_bounds", None
    samples = [v for v in peers if plausible(v)]
    if len(samples) >= 3:
        reference = int(median(samples))
        if value * 2 <= reference or value >= reference * 2:
            return "market_outlier", reference
    recent = (
        PricePoint.objects.filter(
            variant=variant,
            source=source,
            observed_at__gte=timezone.now() - timedelta(days=30),
        )
        .order_by("-observed_at", "-pk")
        .values_list("price", flat=True)[:5]
    )
    samples = [v for v in recent if plausible(v)]
    if samples:
        reference = int(median(samples))
        if value * 2 <= reference or value >= reference * 2:
            return "history_jump", reference
    return "", None


def accept(variant, source, value, peers=()):
    reason, reference = assess(variant, source, value, peers)
    if not reason:
        return True
    PriceRejection.objects.update_or_create(
        variant=variant,
        source=source,
        defaults={"price": value, "reference": reference, "reason": reason},
    )
    return False
