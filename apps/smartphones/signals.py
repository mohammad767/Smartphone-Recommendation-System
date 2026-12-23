from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Chipset, Smartphone
from apps.recommendation.scoring import (
    calculate_and_save_scores,
    calculate_and_save_scores_bulk,
)


@receiver(post_save, sender=Smartphone)
def score_new_or_updated_phone(sender, instance, raw, **kwargs):
    if not raw:
        calculate_and_save_scores(instance)


@receiver(post_save, sender=Chipset)
def rescore_phones_on_chipset_update(sender, instance, raw, created, **kwargs):
    if not raw and not created:
        calculate_and_save_scores_bulk(instance.smartphones.select_related("chipset"))
