from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Brand, Chipset, VariantOffer, PriceCheck, PriceHistory, Smartphone
from apps.recommendation.scoring import (
    calculate_and_save_scores,
    calculate_and_save_scores_bulk,
)


@receiver(post_save, sender=Smartphone)
def score_new_or_updated_phone(sender, instance, raw, **kwargs):
    if not raw:
        if getattr(instance, "_variant_changed", False):
            instance.variants.all().delete()
            PriceCheck.objects.filter(smartphone_id=instance.pk).delete()
            if Smartphone.price_check.related.is_cached(instance):
                Smartphone.price_check.related.delete_cached_value(instance)
        instance.variants.get_or_create(
            ram_gb=instance.ram_gb, storage_gb=instance.storage_gb
        )
        calculate_and_save_scores(instance)


@receiver(post_save, sender=Chipset)
def rescore_phones_on_chipset_update(sender, instance, raw, created, **kwargs):
    if not raw and not created:
        calculate_and_save_scores_bulk(instance.smartphones.select_related("chipset"))


@receiver(pre_save, sender=Smartphone)
def detect_variant_change(sender, instance, raw, **kwargs):
    if raw or instance._state.adding:
        return
    instance._variant_changed = not Smartphone.objects.filter(
        pk=instance.pk,
        brand_id=instance.brand_id,
        name=instance.name,
        zoomit_slug=instance.zoomit_slug,
        ram_gb=instance.ram_gb,
        storage_gb=instance.storage_gb,
        digikala_id=instance.digikala_id,
    ).exists()


@receiver(pre_save, sender=Brand)
def detect_brand_rename(sender, instance, raw, **kwargs):
    if not raw and not instance._state.adding:
        instance._renamed = not Brand.objects.filter(
            pk=instance.pk, name=instance.name
        ).exists()


@receiver(post_save, sender=Brand)
def invalidate_renamed_brand(sender, instance, raw, created, **kwargs):
    if not raw and not created and getattr(instance, "_renamed", False):
        VariantOffer.objects.filter(variant__smartphone__brand=instance).delete()
        PriceCheck.objects.filter(smartphone__brand=instance).delete()


@receiver(post_save, sender=PriceHistory)
def invalidate_edited_quote(sender, instance, raw, created, **kwargs):
    if not raw and not created:
        PriceCheck.objects.filter(verified_price=instance).delete()
