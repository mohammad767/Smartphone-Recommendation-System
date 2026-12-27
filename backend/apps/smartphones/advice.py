"""Compare a verified configuration with same-seller recorded price changes."""

from datetime import timedelta
from statistics import median

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.recommendation.engine import report
from apps.users.models import UserPreference
from config.api_docs import wrapped
from .catalog import available_phones, phone_details
from .models import PhoneVariant, PricePoint
from .serializers import CatalogSerializer
from .public_cache import public_catalog

BANDS = (
    (1, 60000000),
    (60000001, 120000000),
    (120000001, 200000000),
    (200000001, None),
)


def insight(variant):
    current = next(
        available_phones(
            base=phone_details().filter(pk=variant.smartphone_id),
            exact_ram=variant.ram_gb,
            exact_storage=variant.storage_gb,
        ),
        None,
    )
    result = dict(
        status="unavailable",
        current=None,
        source=None,
        days=0,
        median=None,
        change_pct=None,
        minimum=None,
        trend=None,
    )
    if current is None:
        return result
    source = current.effective_check.source
    price = current.latest_price
    result.update(status="insufficient", current=price, source=source)
    today = timezone.localdate()
    # PricePoint records changes, not a series of daily checks. Do not invent missing days.
    points = PricePoint.objects.filter(
        variant=variant,
        source=source,
        observed_at__date__gte=today - timedelta(days=30),
        observed_at__date__lt=today,
    ).order_by("observed_at", "pk")
    closes = {timezone.localdate(p.observed_at): p.price for p in points}
    result["days"] = len(closes)
    if len(closes) < 3:
        return result
    past = list(closes.values())
    center = round(median(past))
    delta = round(100 * (price - center) / center, 1)
    recent = median(past[-3:])
    trend = round(100 * (price - recent) / recent, 1)
    result.update(
        status="low" if delta <= -5 else "high" if delta >= 5 else "typical",
        median=center,
        minimum=min(past),
        change_pct=delta,
        trend=trend,
    )
    return result


class InsightSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=["unavailable", "insufficient", "low", "high", "typical"]
    )
    current = serializers.IntegerField(allow_null=True)
    source = serializers.CharField(allow_null=True)
    days = serializers.IntegerField()
    median = serializers.IntegerField(allow_null=True)
    minimum = serializers.IntegerField(allow_null=True)
    change_pct = serializers.FloatField(allow_null=True)
    trend = serializers.FloatField(allow_null=True)


class VariantAdvice(APIView):
    @extend_schema(responses=wrapped(InsightSerializer))
    def get(self, request, pk):
        variant = get_object_or_404(PhoneVariant, pk=pk)
        return Response({"data": insight(variant)})


class BandSerializer(serializers.Serializer):
    minimum = serializers.IntegerField()
    maximum = serializers.IntegerField(allow_null=True)
    phone = CatalogSerializer(allow_null=True)
    score = serializers.FloatField(allow_null=True)
    reason = serializers.CharField(allow_null=True)


def budget_picks():
    picks = []
    for low, high in BANDS:
        matches, _, _ = report(
            UserPreference(min_price=low, max_price=high), available_only=True
        )
        best = max(matches, key=lambda r: r["balanced_score"], default=None)
        picks.append(
            dict(
                minimum=low,
                maximum=high,
                phone=best["smartphone"] if best else None,
                score=best["balanced_score"] if best else None,
                reason=best["reasons"][0] if best else None,
            )
        )
    return {"data": BandSerializer(picks, many=True).data}


class BudgetPicks(APIView):
    @extend_schema(responses=wrapped(BandSerializer, True))
    def get(self, request):
        return public_catalog({"budget_picks": 1, "available_only": True}, budget_picks)
