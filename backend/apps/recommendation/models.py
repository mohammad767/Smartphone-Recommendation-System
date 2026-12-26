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
