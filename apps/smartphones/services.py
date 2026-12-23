from django.db import transaction
from .models import Smartphone, PriceHistory


@transaction.atomic
def record(phone, amount, url):
    current = Smartphone.objects.select_for_update().get(pk=phone.pk)
    if any(
        getattr(current, f) != getattr(phone, f)
        for f in ("digikala_id", "name", "brand_id", "storage_gb", "ram_gb")
    ):
        raise ValueError("Catalog changed during lookup")

    last = current.price_history.order_by("-created_at", "-pk").first()
    if last and last.price == amount and last.source_url == url:
        return "unchanged"
    PriceHistory.objects.create(smartphone=current, price=amount, source_url=url)
    return "saved"
