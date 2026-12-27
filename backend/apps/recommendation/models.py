from django.conf import settings
from django.db import models


class Feedback(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    smartphone = models.ForeignKey("smartphones.Smartphone", on_delete=models.CASCADE)
    vote = models.SmallIntegerField(choices=[(-1, "Dislike"), (1, "Like")])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "smartphone"], name="one_phone_vote"
            ),
            models.CheckConstraint(
                condition=models.Q(vote__in=[1, -1]), name="valid_phone_vote"
            ),
        ]


class SavedSearch(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    preferences = models.JSONField()
    results = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pk"]


class LearningProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    enabled = models.BooleanField(default=True)
    reset_at = models.DateTimeField(null=True)
    # Last 20 explicit changes to priority ratios. No browsing or price history.
    priorities = models.JSONField(default=list)
    behavior_enabled = models.BooleanField(default=False)
    collaborative_since = models.DateTimeField(null=True)


class Interaction(models.Model):
    """Opt-in, per-account events. No raw session tokens, URLs or search text."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    smartphone = models.ForeignKey(
        "smartphones.Smartphone", null=True, on_delete=models.CASCADE
    )
    kind = models.CharField(max_length=16)
    visit = models.UUIDField(null=True)
    price = models.PositiveBigIntegerField(null=True)
    slate = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["user", "-created_at"])]


class HybridState(models.Model):
    version = models.PositiveBigIntegerField(default=0)
    report = models.JSONField(default=dict)


class HybridPrediction(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    bonuses = models.JSONField()
    trained_at = models.DateTimeField()
