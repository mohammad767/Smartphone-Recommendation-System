from celery import shared_task
from django.utils import timezone
from .behavior import WINDOW
from .models import Interaction


@shared_task(ignore_result=True)
def expire_interactions():
    Interaction.objects.filter(created_at__lt=timezone.now() - WINDOW).delete()


@shared_task(ignore_result=True)
def train_hybrid():
    from .training import train

    return train(publish=True)
