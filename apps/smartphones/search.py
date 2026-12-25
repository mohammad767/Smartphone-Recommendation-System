from django.db.models import Q
from rest_framework import serializers
from .catalog import catalog, available_phones, phone_details


class CatalogFilters(serializers.Serializer):
    q = serializers.CharField(max_length=90, required=False, allow_blank=True)
    brand = serializers.CharField(max_length=100, required=False)
    chipset = serializers.CharField(max_length=100, required=False)
    display = serializers.CharField(max_length=40, required=False)
    min_battery = serializers.IntegerField(
        min_value=0, max_value=100000, required=False
    )
    min_refresh = serializers.IntegerField(min_value=0, max_value=2000, required=False)
    min_ram = serializers.IntegerField(min_value=0, max_value=256, required=False)
    min_storage = serializers.IntegerField(min_value=0, max_value=16384, required=False)
    min_price = serializers.IntegerField(min_value=0, max_value=10**15, required=False)
    max_price = serializers.IntegerField(min_value=0, max_value=10**15, required=False)
    available_only = serializers.BooleanField(default=False)
    sort = serializers.ChoiceField(
        choices=["newest", "price", "-price", "performance", "battery"],
        default="newest",
    )

    def validate(self, data):
        if data.get("min_price", 0) > data.get("max_price", 10**15):
            raise serializers.ValidationError("Invalid price range")
        return data


def search(filters):
    base = phone_details() if filters["available_only"] else catalog()
    for word in filters.get("q", "").split():
        base = base.filter(
            Q(name__icontains=word)
            | Q(brand__name__icontains=word)
            | Q(chipset__name__icontains=word)
        )
    for param, lookup in {
        "brand": "brand__name__iexact",
        "chipset": "chipset__name__icontains",
        "display": "display_type__iexact",
        "min_battery": "battery_mah__gte",
        "min_refresh": "display_refresh_hz__gte",
    }.items():
        if param in filters:
            base = base.filter(**{lookup: filters[param]})
    minimum, maximum = filters.get("min_price"), filters.get("max_price")
    ram, storage = filters.get("min_ram", 0), filters.get("min_storage", 0)
    if filters["available_only"]:
        rows = list(
            available_phones(
                minimum, maximum, base=base, min_ram=ram, min_storage=storage
            )
        )
    else:
        base = base.filter(ram_gb__gte=ram, storage_gb__gte=storage)
        if minimum is not None:
            base = base.filter(latest_price__gte=minimum)
        if maximum is not None:
            base = base.filter(latest_price__lte=maximum)
        rows = list(base)
    sort = filters["sort"]
    if sort in ("price", "-price"):
        sign = 1 if sort == "price" else -1
        rows.sort(
            key=lambda p: (p.latest_price is None, sign * (p.latest_price or 0), p.pk)
        )
    elif sort in ("performance", "battery"):
        rows.sort(key=lambda p: (-getattr(p, sort + "_score"), p.pk))
    else:
        rows.sort(
            key=lambda p: (
                p.release_date is None,
                -p.release_date.toordinal() if p.release_date else 0,
                p.pk,
            )
        )
    return rows
