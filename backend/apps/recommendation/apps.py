from django.apps import AppConfig


class RecommendationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.recommendation"

    def ready(self):
        from django.db.models.signals import post_delete
        from .models import LearningProfile

        post_delete.connect(clear_shared_model, sender=LearningProfile)


def clear_shared_model(sender, instance, **kwargs):
    if instance.collaborative_since:
        from .training import invalidate

        invalidate()
