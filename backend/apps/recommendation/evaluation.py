"""Temporal evaluation against subsequent explicit choices, not unclicked negatives."""

from collections import defaultdict
from datetime import timedelta
from math import log2
from statistics import mean

from django.utils import timezone
from django.db.models import F
from .behavior import active_events

HORIZON = timedelta(days=1)


def metrics(ranked, relevant):
    hits = [int(pk in relevant) for pk in ranked[:5]]
    ideal = sum(1 / log2(i + 2) for i in range(min(5, len(relevant))))
    return (
        sum(hits) / len(relevant) if relevant else 0,
        sum(hit / log2(i + 2) for i, hit in enumerate(hits)) / ideal if ideal else 0,
    )


def cases(since=None, until=None, *, shared=False):
    end = until or timezone.now()
    rows = active_events().filter(created_at__lte=end)
    if shared:
        rows = rows.filter(
            created_at__gte=F("user__learningprofile__collaborative_since")
        )
    if since:
        rows = rows.filter(created_at__gte=since)
    by_user = defaultdict(list)
    for event in rows.order_by("user_id", "created_at", "pk").iterator():
        by_user[event.user_id].append(event)
    for user, events in by_user.items():
        for i, event in enumerate(events):
            if event.kind != "slate" or event.created_at + HORIZON > end:
                continue
            slate = event.slate
            eligible = {r[0] for r in slate["rows"]}
            relevant = set()
            for future in events[i + 1 :]:
                if future.created_at > event.created_at + HORIZON:
                    break
                if future.smartphone_id in eligible and future.kind in (
                    "favorite",
                    "like",
                    "alert",
                ):
                    relevant.add(future.smartphone_id)
                if future.kind == "dislike":
                    relevant.discard(future.smartphone_id)
            yield user, slate, relevant


def evaluate():
    scores = []
    brands = []
    outside = total = 0
    for _, slate, truth in cases():
        top = slate["rows"][: min(5, slate["shown"])]
        if not top:
            continue
        brands.append(len({r[3] for r in top}) / len(top))
        for _, _, price, *_ in top:
            total += 1
            outside += int(
                price < (slate["min"] or 0) or price > (slate["max"] or float("inf"))
            )
        if truth and slate["shown"] >= min(5, len(slate["rows"])):
            scores.append(metrics([row[0] for row in top], truth))
    return {
        "slates": len(brands),
        "labeled": len(scores),
        "Recall@5": mean(s[0] for s in scores) if scores else None,
        "NDCG@5": mean(s[1] for s in scores) if scores else None,
        "brand_diversity": mean(brands) if brands else None,
        "outside_budget": outside / total if total else None,
    }
