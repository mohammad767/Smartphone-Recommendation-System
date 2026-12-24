from datetime import timedelta

from django.db.models import OuterRef, Subquery
from django.utils import timezone

from .models import PriceCheck, PriceHistory, Smartphone


def catalog(*, available_only=False):
    """Use one query for the last recorded price and the independent lookup status."""
    latest = PriceHistory.objects.filter(smartphone=OuterRef("pk")).order_by(
        "-created_at", "-pk"
    )
    phones = Smartphone.objects.select_related(
        "brand", "chipset", "price_check"
    ).annotate(
        latest_price=Subquery(latest.values("price")[:1]),
        source_url=Subquery(latest.values("source_url")[:1]),
        priced_at=Subquery(latest.values("created_at")[:1]),
    )
    if available_only:
        phones = phones.filter(
            price_check__status=PriceCheck.Status.AVAILABLE,
            price_check__checked_at__gte=timezone.now() - timedelta(hours=24),
            price_check__verified_price_id=Subquery(latest.values("pk")[:1]),
        )
    return phones
