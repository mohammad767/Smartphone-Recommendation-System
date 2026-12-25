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
