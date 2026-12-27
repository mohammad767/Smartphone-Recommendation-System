from django.utils import timezone
from .models import PriceAlert, PricePoint, PriceNotification


def observe(variant, source, price, url):
    """Called under the sync transaction. Notify once per target, even on a flat price."""
    last = (
        PricePoint.objects.filter(variant=variant, source=source)
        .order_by("-observed_at", "-pk")
        .first()
    )
    if not last or last.price != price:
        PricePoint.objects.create(
            variant=variant, source=source, price=price, observed_at=timezone.now()
        )
    alerts = PriceAlert.objects.select_for_update(of=("self",)).filter(
        variant=variant, target_price__gte=price, notification__isnull=True
    )
    PriceNotification.objects.bulk_create(
        [
            PriceNotification(
                alert=alert,
                price=price,
                source=source,
                source_url=url,
                email_status="pending" if alert.email_enabled else "off",
                next_attempt=timezone.now() if alert.email_enabled else None,
            )
            for alert in alerts
        ]
    )
