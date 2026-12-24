from apps.smartphones.catalog import catalog


def filter_by_price(preference, *, available_only=False):
    min_price = preference.min_price
    max_price = preference.max_price
    smartphones = catalog(available_only=available_only).filter(
        latest_price__isnull=False
    )

    if min_price is not None:
        smartphones = smartphones.filter(latest_price__gte=min_price)

    if max_price is not None:
        smartphones = smartphones.filter(latest_price__lte=max_price)

    return smartphones
