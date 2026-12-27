from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.db.models import F
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView
from config.api_docs import wrapped
from .catalog import catalog, available_phones, phone_details
from .models import (
    Favorite,
    PhoneVariant,
    PricePoint,
    PriceAlert,
    PriceNotification,
    Smartphone,
)
from .serializers import CatalogSerializer
from .alert_email import eligible, configured
from apps.recommendation.behavior import record
from apps.recommendation.models import Interaction


class PointSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricePoint
        fields = ["source", "price", "observed_at"]


class PriceSeries(APIView):
    @extend_schema(responses=wrapped(PointSerializer, True))
    def get(self, request, pk):
        """Up to 500 most recent verified price changes per configuration in chronological order."""
        variant = get_object_or_404(PhoneVariant, pk=pk)
        points = PricePoint.objects.filter(variant=variant).order_by(
            "-observed_at", "-pk"
        )[:500]
        return Response({"data": PointSerializer(list(points)[::-1], many=True).data})


class SimilarSerializer(CatalogSerializer):
    similarity = serializers.FloatField()

    class Meta(CatalogSerializer.Meta):
        fields = CatalogSerializer.Meta.fields + ["similarity"]


class SimilarFilters(serializers.Serializer):
    available_only = serializers.BooleanField(default=True)
    max_price = serializers.IntegerField(min_value=1, max_value=10**15, required=False)
    limit = serializers.IntegerField(min_value=1, max_value=20, default=5)


def similarity(a, b):
    # All four normalized hardware scores have equal weight.
    distance = (
        sum(
            abs(getattr(a, f) - getattr(b, f))
            for f in (
                "performance_score",
                "battery_score",
                "display_score",
                "camera_score",
            )
        )
        / 4
    )
    if a.latest_price and b.latest_price:
        price_gap = (
            100
            * abs(a.latest_price - b.latest_price)
            / max(a.latest_price, b.latest_price)
        )
        distance = distance * 0.7 + price_gap * 0.3
    return round(max(0, 100 - distance), 2)


class SimilarPhones(APIView):
    @extend_schema(
        parameters=[SimilarFilters], responses=wrapped(SimilarSerializer, True)
    )
    def get(self, request, pk):
        params = SimilarFilters(data=request.query_params)
        params.is_valid(raise_exception=True)
        options = params.validated_data
        base = get_object_or_404(catalog(), pk=pk)
        if options["available_only"]:
            base.latest_price = None
            base = next(available_phones(base=phone_details().filter(pk=pk)), base)
            candidates = available_phones(max_price=options.get("max_price"))
        else:
            candidates = catalog().filter(latest_price__gt=0)
            if "max_price" in options:
                candidates = candidates.filter(latest_price__lte=options["max_price"])
        rows = []
        for phone in candidates:
            if phone.pk != pk:
                phone.similarity = similarity(base, phone)
                rows.append(phone)
        rows.sort(key=lambda p: (-p.similarity, p.latest_price, p.pk))
        return Response(
            {"data": SimilarSerializer(rows[: options["limit"]], many=True).data}
        )


@method_decorator(never_cache, name="dispatch")
class PersonalView(APIView):
    authentication_classes = [JWTAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]


class Favorites(PersonalView):

    @extend_schema(responses=wrapped(CatalogSerializer, True))
    def get(self, request):
        rows = (
            catalog()
            .filter(favorite__user=request.user)
            .order_by("-favorite__created_at")
        )
        return Response({"data": CatalogSerializer(rows, many=True).data})


class FavoriteToggle(PersonalView):

    @extend_schema(request=None, responses={204: None})
    def put(self, request, pk):
        phone = get_object_or_404(Smartphone, pk=pk)
        _, created = Favorite.objects.get_or_create(user=request.user, smartphone=phone)
        if created:
            record(request, "favorite", [phone.pk])
        return Response(status=204)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        Favorite.objects.filter(user=request.user, smartphone_id=pk).delete()
        Interaction.objects.filter(
            user=request.user, kind="favorite", smartphone_id=pk
        ).delete()
        return Response(status=204)


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceNotification
        fields = [
            "price",
            "source",
            "source_url",
            "sent_at",
            "read",
            "email_status",
            "email_sent_at",
        ]


class AlertSerializer(serializers.ModelSerializer):
    notification = NotificationSerializer(read_only=True, allow_null=True)
    phone = serializers.CharField(source="variant.smartphone.name")
    ram_gb = serializers.IntegerField(source="variant.ram_gb")
    storage_gb = serializers.IntegerField(source="variant.storage_gb")

    class Meta:
        model = PriceAlert
        fields = [
            "variant_id",
            "phone",
            "ram_gb",
            "storage_gb",
            "target_price",
            "email_enabled",
            "created_at",
            "notification",
        ]


class TargetSerializer(serializers.Serializer):
    email_enabled = serializers.BooleanField(required=False)
    target_price = serializers.IntegerField(min_value=1, max_value=10**15)


class Alerts(PersonalView):

    @extend_schema(responses=wrapped(AlertSerializer, True))
    def get(self, request):
        rows = (
            PriceAlert.objects.filter(user=request.user)
            .select_related("variant__smartphone", "notification")
            .order_by(F("notification__sent_at").desc(nulls_last=True), "-created_at")
        )
        return Response({"data": AlertSerializer(rows, many=True).data})


class AlertDetail(PersonalView):

    @extend_schema(request=TargetSerializer, responses=wrapped(AlertSerializer))
    @transaction.atomic
    def put(self, request, pk):
        """Create or change a target. A changed target starts a new watch."""
        data = TargetSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        variant = get_object_or_404(PhoneVariant.objects.select_for_update(), pk=pk)
        target = data.validated_data["target_price"]
        email = data.validated_data.get("email_enabled")
        if email and not eligible(request.user):
            return Response({"detail": "Verified email login required."}, status=400)
        if email and not configured():
            return Response({"detail": "Email unavailable."}, status=503)
        alert, created = PriceAlert.objects.select_for_update().get_or_create(
            user=request.user, variant=variant, defaults={"target_price": target}
        )
        if created:
            record(request, "alert", [variant.smartphone_id])
        if email is not None and email != alert.email_enabled:
            alert.email_enabled = email
            alert.save(update_fields=["email_enabled"])
            if not email:
                PriceNotification.objects.filter(
                    alert=alert, email_status="pending"
                ).update(email_status="cancelled", next_attempt=None)
        if alert.target_price != target:
            PriceNotification.objects.filter(alert=alert).delete()
            alert.target_price = target
            alert.created_at = timezone.now()
            alert.save()
        return Response({"data": AlertSerializer(alert).data})

    @extend_schema(request=None, responses={204: None})
    def patch(self, request, pk):
        """Mark my notification as read."""
        notification = get_object_or_404(
            PriceNotification, alert__user=request.user, alert__variant_id=pk
        )
        notification.read = True
        notification.save(update_fields=["read"])
        return Response(status=204)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        alerts = PriceAlert.objects.filter(user=request.user, variant_id=pk)
        phone_id = alerts.values_list("variant__smartphone_id", flat=True).first()
        alerts.delete()
        if (
            phone_id
            and not PriceAlert.objects.filter(
                user=request.user, variant__smartphone_id=phone_id
            ).exists()
        ):
            Interaction.objects.filter(
                user=request.user, kind="alert", smartphone_id=phone_id
            ).delete()
        return Response(status=204)
