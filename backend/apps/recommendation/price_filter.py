from apps.smartphones.models import Smartphone
from apps.smartphones.catalog import catalog, available_phones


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
