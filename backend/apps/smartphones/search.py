from .query import parse
from apps.recommendation.learning import learn
from apps.recommendation.engine import match
from apps.users.models import UserPreference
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
        choices=[
            "relevance",
            "personal",
            "newest",
            "price",
            "-price",
            "performance",
            "battery",
        ],
        required=False,
    )

    def validate(self, data):
        if data.get("min_price", 0) > data.get("max_price", 10**15):
            raise serializers.ValidationError("Invalid price range")
        data.setdefault("sort", "relevance" if data.get("q") else "newest")
        try:
            query = parse(data.get("q", ""))
        except ValueError:
            raise serializers.ValidationError("Conflicting search requirements")
        if query.maximum is not None:
            data["max_price"] = min(query.maximum, data.get("max_price", 10**15))
        if data["sort"] == "personal" and not data["available_only"]:
            raise serializers.ValidationError(
                "Personal ranking requires verified prices"
            )
        return data


def search(filters, user=None):
    query = parse(filters.get("q", ""))
    base = phone_details() if filters["available_only"] else catalog()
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
                minimum,
                maximum,
                base=base,
                min_ram=ram,
                min_storage=storage,
                exact_ram=query.ram,
                exact_storage=query.storage,
            )
        )
    else:
        base = base.filter(ram_gb__gte=ram, storage_gb__gte=storage)
        if query.ram is not None:
            base = base.filter(ram_gb=query.ram)
        if query.storage is not None:
            base = base.filter(storage_gb=query.storage)
        if minimum is not None:
            base = base.filter(latest_price__gte=minimum)
        if maximum is not None:
            base = base.filter(latest_price__lte=maximum)
        rows = list(base)
    relevance = {p.pk: query.relevance(p) for p in rows}
    rows = [p for p in rows if relevance[p.pk] is not None]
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
    if sort in ("relevance", "personal"):
        if sort == "personal":
            pref = UserPreference.objects.filter(user=user).first() or UserPreference()
            profile = learn(pref, user)
            rows.sort(
                key=lambda p: match(
                    p, pref, profile.weights, profile.votes, profile.favorites
                )["score"],
                reverse=True,
            )
        if query.intents:
            rows.sort(
                key=lambda p: sum(getattr(p, k + "_score") for k in query.intents),
                reverse=True,
            )
        rows.sort(key=lambda p: relevance[p.pk], reverse=True)
    return rows
