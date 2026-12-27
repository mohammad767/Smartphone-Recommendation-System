"""Small, reversible content-based adjustments to the current priorities."""

from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.smartphones.models import Favorite, Smartphone
from apps.users.models import UserPreference
from .models import Feedback, LearningProfile, SavedSearch
from .scoring import get_phone_scores

KEYS = ("performance", "camera", "battery", "display")
HALF_LIFE = 30
MAX_SHIFT = 0.20


def ratios(values):
    total = sum(values.values())
    return {k: v / total for k, v in values.items()} if total else {}


def priorities(preference):
    return ratios({k: getattr(preference, k + "_weight") for k in KEYS})


@transaction.atomic
def remember(preference):
    profile, _ = LearningProfile.objects.select_for_update().get_or_create(
        user=preference.user
    )
    if not profile.enabled:
        return
    weights = priorities(preference)
    now = timezone.now().timestamp()
    samples = profile.priorities
    # Repeating the same priorities or changing only the budget carries no new evidence.
    if samples and samples[-1]["weights"] == weights:
        return
    profile.priorities = [*samples[-19:], {"time": now, "weights": weights}]
    profile.save(update_fields=["priorities"])


@dataclass
class RankingProfile:
    weights: dict
    votes: dict
    favorites: set
    summary: dict
    behavior: dict | None = None


def percentages(weights):
    return {k: round(v * 100, 2) for k, v in weights.items()}


def learn(preference, user, visit=None):
    base = priorities(preference)
    summary = dict(
        enabled=False,
        base=percentages(base),
        preferences=0,
        searches=0,
        interactions=0,
        session_models=0,
        votes=0,
        favorites=0,
    )
    if user is None or not base:
        return RankingProfile(base, {}, set(), summary)
    profile = LearningProfile.objects.filter(user=user).first() or LearningProfile()
    if not profile.enabled:
        return RankingProfile(base, {}, set(), summary)
    summary["enabled"] = True
    now = timezone.now()
    cutoff = max(
        now - timedelta(days=180), profile.reset_at or now - timedelta(days=180)
    )

    def decay(stamp):
        return 2 ** (-max(0, now.timestamp() - stamp) / (86400 * HALF_LIFE))

    # A saved choice supplies relative preferences, never a new price or brand.
    samples = [
        (s["time"], s["weights"], "preferences")
        for s in profile.priorities
        if s["time"] > cutoff.timestamp()
    ]
    if not profile.priorities and not profile.reset_at:
        # Accounts created before priority tracking may already have preferences.
        existing = UserPreference.objects.filter(
            user=user, updated_at__gt=cutoff
        ).first()
        if existing and (weights := priorities(existing)):
            samples.append((existing.updated_at.timestamp(), weights, "preferences"))
    for search in SavedSearch.objects.filter(user=user, created_at__gt=cutoff).only(
        "preferences", "created_at"
    )[:20]:
        weights = ratios({k: search.preferences.get(k + "_weight", 0) for k in KEYS})
        if weights:
            samples.append((search.created_at.timestamp(), weights, "searches"))

    shifts = dict.fromkeys(KEYS, 0.0)
    mass = 0.0
    seen = set()
    for stamp, weights, source in sorted(samples, key=lambda row: row[0], reverse=True):
        # Saving both the settings and their results on the same day counts once.
        key = (int(stamp // 86400), tuple(weights[k] for k in KEYS))
        if key in seen:
            continue
        seen.add(key)
        summary[source] += 1
        strength = decay(stamp)
        mass += strength
        for k in KEYS:
            shifts[k] += strength * (weights[k] - 0.25)

    votes = {}
    favorites = set()
    signals = {}
    for pk, vote, updated in Feedback.objects.filter(
        user=user, updated_at__gt=cutoff
    ).values_list("smartphone_id", "vote", "updated_at"):
        votes[pk] = vote
        signals[pk] = vote * decay(updated.timestamp())
    for pk, created in Favorite.objects.filter(
        user=user, created_at__gt=cutoff
    ).values_list("smartphone_id", "created_at"):
        if pk not in votes:
            favorites.add(pk)
            signals[pk] = 0.5 * decay(created.timestamp())
    summary.update(votes=len(votes), favorites=len(favorites))
    for phone in Smartphone.objects.filter(pk__in=signals).only(
        "pk", *(k + "_score" for k in KEYS)
    ):
        scores = get_phone_scores(phone)
        mean = sum(scores.values()) / len(scores)
        strength = signals[phone.pk]
        mass += abs(strength)
        for k in KEYS:
            shifts[k] += strength * (scores[k] - mean) / 100

    # Shrink sparse evidence. Multiplication keeps excluded criteria at zero.
    adjusted = {
        k: w * (1 + max(-MAX_SHIFT, min(MAX_SHIFT, shifts[k] / (mass + 1))))
        for k, w in base.items()
    }
    # Keep at least half the gap between explicitly ordered priorities.
    # Equal priorities can freely separate according to historical evidence.
    scale = 1.0
    for high in KEYS:
        for low in KEYS:
            gap = base[high] - base[low]
            loss = gap - (adjusted[high] - adjusted[low])
            if gap > 0 and loss > gap / 2:
                scale = min(scale, gap / (2 * loss))
    final = {k: w + scale * (adjusted[k] - w) for k, w in base.items()}
    behavior = None
    if profile.behavior_enabled:
        from .behavior import context

        behavior = context(user, visit, votes)
        if profile.collaborative_since:
            from .training import bonuses_for

            behavior["hybrid"] = bonuses_for(user)
        summary.update(
            interactions=behavior["count"], session_models=len(behavior["session"])
        )
    return RankingProfile(ratios(final), votes, favorites, summary, behavior)
