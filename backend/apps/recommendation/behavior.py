"""First-party, opt-in signals with a separate short-lived visit context."""

from collections import Counter
from datetime import timedelta
from statistics import median
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from apps.smartphones.catalog import available_phones
from apps.smartphones.models import Smartphone
from .models import Interaction, LearningProfile

WINDOW = timedelta(days=90)
SESSION = timedelta(minutes=30)
STRENGTH = {
    "view": 0.15,
    "compare": 0.3,
    "alert": 0.6,
    "favorite": 0.8,
    "like": 1,
    "dislike": -1,
}


def active_events():
    return Interaction.objects.filter(
        user__learningprofile__behavior_enabled=True,
        user__learningprofile__enabled=True,
        created_at__gte=timezone.now() - WINDOW,
    )


@transaction.atomic
def record(request, kind, ids=(), *, slate=None):
    if not request.user.is_authenticated:
        return
    profile = (
        LearningProfile.objects.select_for_update()
        .filter(user=request.user, enabled=True, behavior_enabled=True)
        .first()
    )
    if not profile:
        return
    visit = request.session.setdefault("recommendation_visit", str(uuid4()))
    events = Interaction.objects.filter(user=request.user)
    now = timezone.now()
    events.filter(created_at__lt=now - WINDOW).delete()
    recent = events.filter(
        visit=visit, kind=kind, created_at__gte=now - timedelta(minutes=5)
    )
    if slate is not None:
        if not recent.filter(slate=slate).exists():
            events.create(user=request.user, kind=kind, visit=visit, slate=slate)
    else:
        ids = set(ids) - set(recent.values_list("smartphone_id", flat=True))
        if not ids:
            return
        prices = {
            p.pk: p.latest_price
            for p in available_phones(base=Smartphone.objects.filter(pk__in=ids))
        }
        Interaction.objects.bulk_create(
            [
                Interaction(
                    user=request.user,
                    visit=visit,
                    kind=kind,
                    smartphone_id=pk,
                    price=prices.get(pk),
                )
                for pk in ids
            ]
        )
    events.filter(pk__in=events.order_by("-pk").values("pk")[500:]).delete()


def log_results(request, items, preference, ranking, page_size):
    # Store only the leading candidate pool, in order, and what was returned.
    record(
        request,
        "slate",
        slate={
            "rows": [
                [
                    r["smartphone"].pk,
                    r["score"],
                    r["latest_price"],
                    r["smartphone"].brand_id,
                    r["feedback"],
                    r.get("content_score", r["score"]),
                ]
                for r in items[:50]
            ],
            "ranking": ranking,
            "shown": min(page_size, len(items), 50),
            "min": preference.min_price,
            "max": preference.max_price,
        },
    )


def context(user, visit, votes):
    """Use one strongest signal per model, with direct votes taking precedence."""
    now = timezone.now()
    recent, lasting = {}, {}
    events = (
        active_events()
        .filter(user=user, kind__in=STRENGTH)
        .select_related("smartphone")
        .order_by("-pk")
    )
    for event in events:
        pk = event.smartphone_id
        if not pk or votes.get(pk, 0) < 0 or event.kind == "dislike":
            continue
        same = (
            visit
            and str(event.visit) == str(visit)
            and now - event.created_at <= SESSION
        )
        dest = recent if same else lasting
        strength = STRENGTH[event.kind] * 2 ** (
            -((now - event.created_at).total_seconds() / 86400) / 30
        )
        if strength > dest.get(pk, (0,))[0]:
            dest[pk] = (strength, event.smartphone.brand_id, event.price)
    # A new visit can change the intent, but never changes explicit constraints.
    evidence = recent if len(recent) >= 2 else {**lasting, **recent}
    brands = Counter()
    prices = []
    for weight, brand, price in evidence.values():
        brands[brand] += weight
        if price:
            prices.append(price)
    return {
        "brands": (
            {brand: mass / (1 + sum(brands.values())) for brand, mass in brands.items()}
            if len(evidence) >= 2
            else {}
        ),
        "typical": median(prices) if len(prices) >= 2 else None,
        "session": set(recent),
        "count": len(evidence),
    }


def adjust(item, preference, signals):
    phone = item["smartphone"]
    if not signals or item["feedback"] < 0:
        return
    bonus = 0
    if not preference.preferred_brand_id:
        bonus += 2 * signals["brands"].get(phone.brand_id, 0)
    if phone.pk in signals["session"]:
        bonus += 0.5
    typical = signals["typical"]
    if typical:
        bonus += max(0, 1 - abs(item["latest_price"] - typical) / typical)
    if bonus >= 0.01 and item["score"] < 100:
        change = round(min(bonus, 100 - item["score"]), 2)
        item["score"] = round(item["score"] + change, 2)
        item["reasons"].append(
            f"{change:g} امتیاز برای نزدیکی به مدل‌ها، برند یا قیمت‌های بررسی‌شدهٔ شما"
        )


def diversify(items):
    """Preserve the winner. Prefer different brands among near-ties in the first five."""
    items = list(items)
    for i in range(2, min(len(items), 5)):
        used = Counter(x["smartphone"].brand_id for x in items[:i])
        if used[items[i]["smartphone"].brand_id] < 2:
            continue
        for j in range(i + 1, len(items)):
            if items[i]["score"] - items[j]["score"] > 2:
                break
            if not used[items[j]["smartphone"].brand_id]:
                items.insert(i, items.pop(j))
                break
    return items
