from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .public_cache import changed
from .models import Brand, Chipset, VariantOffer, PriceCheck, PriceHistory, Smartphone
from apps.recommendation.scoring import (
    calculate_and_save_scores,
    calculate_and_save_scores_bulk,
)


@receiver(post_save, sender=Smartphone)
def score_new_or_updated_phone(sender, instance, raw, **kwargs):
    if not raw:
        if getattr(instance, "_variant_changed", False):
            if instance._model_changed:
                instance.variants.all().delete()
            else:
                VariantOffer.objects.filter(variant__smartphone=instance).delete()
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
    identity = Smartphone.objects.filter(
        pk=instance.pk,
        brand_id=instance.brand_id,
        name=instance.name,
        zoomit_slug=instance.zoomit_slug,
    )
    instance._model_changed = not identity.exists()
    instance._variant_changed = (
        instance._model_changed
        or not identity.filter(
            ram_gb=instance.ram_gb,
            storage_gb=instance.storage_gb,
            digikala_id=instance.digikala_id,
        ).exists()
    )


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


# VariantOffer is bulk-replaced by listings, which invalidates explicitly.

for model in (Brand, Chipset, Smartphone, PriceHistory, PriceCheck, VariantOffer):
    post_save.connect(changed, sender=model)
    post_delete.connect(changed, sender=model)
