from apps.smartphones.models import PriceHistory, Smartphone
from django.db.models import OuterRef, Subquery


def filter_by_price(preference):
    min_price = preference.min_price
    max_price = preference.max_price

    latest_price_sq = PriceHistory.objects.filter(smartphone=OuterRef("pk")).order_by(
        "-created_at", "-id"
    )

    smartphones = (
        Smartphone.objects.select_related("brand", "chipset")
        .annotate(
            latest_price=Subquery(latest_price_sq.values("price")[:1]),
            source_url=Subquery(latest_price_sq.values("source_url")[:1]),
            priced_at=Subquery(latest_price_sq.values("created_at")[:1]),
        )
        .filter(latest_price__isnull=False)
    )

    if min_price is not None:
        smartphones = smartphones.filter(latest_price__gte=min_price)

    if max_price is not None:
        smartphones = smartphones.filter(latest_price__lte=max_price)

    return smartphones
