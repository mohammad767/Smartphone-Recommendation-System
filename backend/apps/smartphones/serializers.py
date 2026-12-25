from datetime import timedelta
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Brand,
    Chipset,
    Smartphone,
    PriceHistory,
    PriceCheck,
    PhoneVariant,
    VariantOffer,
)


# =====================
# Brand
# =====================


class BrandSerializer(serializers.ModelSerializer):

    class Meta:
        model = Brand
        fields = [
            "id",
            "name",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


# =====================
# Chipset
# =====================


class ChipsetSerializer(serializers.ModelSerializer):

    class Meta:

        model = Chipset

        fields = [
            "id",
            "name",
            "benchmark_url",
            "antutu_score",
            "geekbench_multi",
            "geekbench_single",
            "cpu_cores",
            "cpu_frequency_ghz",
            "gpu",
            "gpu_frequency_mhz",
        ]


class ChipsetWriteSerializer(serializers.ModelSerializer):

    class Meta:

        model = Chipset

        fields = [
            "name",
            "antutu_score",
            "geekbench_multi",
            "geekbench_single",
            "cpu_cores",
            "cpu_frequency_ghz",
            "gpu",
            "gpu_frequency_mhz",
        ]


# =====================
# Smartphone Read
# =====================


class PriceCheckSerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceCheck
        fields = ["source", "status", "checked_at", "verified_price_id", "reason"]


class SmartphoneReadSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    def get_image_url(self, obj) -> str | None:
        return next(iter(obj.details.get("photos", [])), None)

    performance_estimated = serializers.SerializerMethodField()

    def get_performance_estimated(self, obj) -> bool:
        return obj.chipset.antutu_score is None and not (
            obj.chipset.geekbench_single and obj.chipset.geekbench_multi
        )

    price_check = PriceCheckSerializer(
        source="effective_check", read_only=True, allow_null=True
    )

    brand = BrandSerializer()

    chipset = ChipsetSerializer()

    class Meta:

        model = Smartphone

        fields = [
            "id",
            "name",
            "price_check",
            "performance_estimated",
            "zoomit_slug",
            "image_url",
            "brand",
            "release_date",
            "chipset",
            "ram_gb",
            "storage_gb",
            "storage_type",
            "battery_mah",
            "fast_charging_w",
            "display_type",
            "display_refresh_hz",
            "display_ppi",
            "main_camera_mp",
            "created_at",
            "updated_at",
        ]


# =====================
# Smartphone Write
# =====================


class CatalogSerializer(SmartphoneReadSerializer):
    latest_price = serializers.IntegerField(read_only=True, allow_null=True)
    priced_at = serializers.DateTimeField(read_only=True, allow_null=True)
    source_url = serializers.CharField(read_only=True, allow_null=True)

    class Meta(SmartphoneReadSerializer.Meta):
        fields = SmartphoneReadSerializer.Meta.fields + [
            "latest_price",
            "priced_at",
            "source_url",
        ]


class SmartphoneWriteSerializer(serializers.ModelSerializer):

    brand = serializers.PrimaryKeyRelatedField(queryset=Brand.objects.all())

    chipset = serializers.PrimaryKeyRelatedField(queryset=Chipset.objects.all())

    class Meta:

        model = Smartphone

        fields = [
            "name",
            "brand",
            "release_date",
            "chipset",
            "ram_gb",
            "storage_gb",
            "storage_type",
            "battery_mah",
            "fast_charging_w",
            "display_type",
            "display_refresh_hz",
            "display_ppi",
            "main_camera_mp",
        ]

    def validate_name(self, value):

        if not value.strip():
            raise serializers.ValidationError("Name cannot be empty.")

        return value

    def validate_ram_gb(self, value):

        if value <= 0:
            raise serializers.ValidationError("RAM must be positive.")

        return value

    def validate_storage_gb(self, value):

        if value <= 0:
            raise serializers.ValidationError("Storage must be positive.")

        return value

    def validate_battery_mah(self, value):

        if value <= 0:
            raise serializers.ValidationError("Battery must be positive.")

        return value

    def validate_main_camera_mp(self, value):

        if value <= 0:
            raise serializers.ValidationError("Camera must be positive.")

        return value


# =====================
# Price History
# =====================


class PriceHistoryReadSerializer(serializers.ModelSerializer):

    class Meta:

        model = PriceHistory

        fields = [
            "id",
            "price",
            "source_url",
            "created_at",
        ]


class PriceHistoryWriteSerializer(serializers.ModelSerializer):

    smartphone = serializers.PrimaryKeyRelatedField(queryset=Smartphone.objects.all())

    class Meta:

        model = PriceHistory

        fields = [
            "smartphone",
            "price",
        ]

    def validate_price(self, value):

        if value <= 0:

            raise serializers.ValidationError("Price must be greater than zero.")

        return value


# =====================
# Smartphone Detail
# =====================


class OfferSerializer(serializers.ModelSerializer):
    class Meta:
        model = VariantOffer
        fields = ["price", "source", "source_url", "checked_at"]


def has_verified_primary(phone):
    check = phone.effective_check
    return bool(
        check
        and check.status == PriceCheck.Status.AVAILABLE
        and phone.last_id
        and check.verified_price_id == phone.last_id
        and check.checked_at >= timezone.now() - timedelta(hours=24)
    )


class VariantSerializer(serializers.ModelSerializer):
    offers = OfferSerializer(many=True, read_only=True)

    def to_representation(self, variant):
        data = super().to_representation(variant)
        phone = variant.smartphone
        check = phone.effective_check
        if has_verified_primary(phone) and (variant.ram_gb, variant.storage_gb) == (
            phone.ram_gb,
            phone.storage_gb,
        ):
            data["offers"].append(
                OfferSerializer(
                    dict(
                        price=phone.latest_price,
                        source=check.source,
                        source_url=phone.source_url,
                        checked_at=check.checked_at,
                    )
                ).data
            )
            data["offers"].sort(key=lambda row: row["price"])
        return data

    class Meta:
        model = PhoneVariant
        fields = ["id", "ram_gb", "storage_gb", "offers"]


class SmartphoneDetailSerializer(CatalogSerializer):
    variants = VariantSerializer(many=True)
    price_history = PriceHistoryReadSerializer(many=True, read_only=True)

    class Meta(CatalogSerializer.Meta):
        fields = CatalogSerializer.Meta.fields + [
            "price_history",
            "variants",
            "details",
        ]


class ComparisonSerializer(CatalogSerializer):
    verified_primary_price = serializers.SerializerMethodField()

    def get_verified_primary_price(self, phone) -> int | None:
        values = [phone.primary_offer]
        if has_verified_primary(phone):
            values.append(phone.latest_price)
        return min((v for v in values if v is not None), default=None)

    class Meta(CatalogSerializer.Meta):
        fields = CatalogSerializer.Meta.fields + [
            "verified_primary_price",
            "camera_score",
            "battery_score",
            "display_score",
            "performance_score",
        ]
