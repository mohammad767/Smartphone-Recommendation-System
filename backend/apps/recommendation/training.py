from collections import defaultdict
from datetime import timedelta
from statistics import mean

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .behavior import STRENGTH, active_events
from .collaborative import neighbors, bpr
from .evaluation import cases, metrics
from .models import HybridState, HybridPrediction

MIN_USERS = 10
MIN_CASES = 30


def training_matrix(before):
    # Only observations recorded AFTER the separate collaborative opt-in.
    rows = (
        active_events()
        .filter(
            created_at__lt=before,
            created_at__gte=F("user__learningprofile__collaborative_since"),
            kind__in=STRENGTH,
        )
        .order_by("user_id", "smartphone_id", "pk")
    )
    matrix = defaultdict(dict)
    for uid, pk, kind in rows.values_list(
        "user_id", "smartphone_id", "kind"
    ).iterator():
        row = matrix[uid]
        if kind == "dislike":
            row[pk] = -1
        elif row.get(pk) != -1:
            row[pk] = max(row.get(pk, 0), STRENGTH[kind])
    return {
        uid: row for uid, row in matrix.items() if sum(v > 0 for v in row.values()) >= 2
    }


def fit(matrix):
    knn = neighbors(matrix)
    return {"neighbors": knn, "bpr": bpr(matrix, knn)}


def compare(models, examples):
    results = {}
    for name, predictions in {"content": {}, **models}.items():
        sample = []
        for user, rows, truth in examples:
            ranked = rerank(rows, predictions.get(user, {}))
            sample.append(metrics(ranked, truth))
        if sample:
            results[name] = {
                "Recall@5": mean(x[0] for x in sample),
                "NDCG@5": mean(x[1] for x in sample),
            }
    return results


def winner(scores, n, users):
    if n < MIN_CASES or users < MIN_USERS:
        return None
    base = scores["content"]
    better = [
        k
        for k, v in scores.items()
        if v["Recall@5"] >= base["Recall@5"] and v["NDCG@5"] >= base["NDCG@5"] + 0.01
    ]
    return max(better, key=lambda k: scores[k]["NDCG@5"], default=None)


def train(publish=False):
    state = HybridState.objects.filter(pk=1).first()
    version = state.version if state else 0
    now = timezone.now()
    cutoff = now - timedelta(days=14)
    matrix = training_matrix(cutoff)
    examples = [
        (user, slate["rows"], truth)
        for user, slate, truth in cases(cutoff, now, shared=True)
        if user in matrix
        and truth
        and slate["ranking"] == "score"
        and slate["shown"] >= 5
    ]
    participants = len({uid for uid, _, _ in examples})
    scores = compare(fit(matrix), examples) if examples else {}
    selected = winner(scores, len(examples), participants)
    summary = {
        "training_users": len(matrix),
        "validation_users": participants,
        "labeled": len(examples),
        "metrics": scores,
        "selected": selected,
    }
    if not publish:
        return summary
    predictions = fit(training_matrix(now))[selected] if selected else {}
    with transaction.atomic():
        state, _ = HybridState.objects.select_for_update().get_or_create(pk=1)
        if state.version != version:
            return {**summary, "published": False, "reason": "data_changed"}
        HybridPrediction.objects.all().delete()
        HybridPrediction.objects.bulk_create(
            [
                HybridPrediction(user_id=user, bonuses=bonuses, trained_at=now)
                for user, bonuses in predictions.items()
                if bonuses
            ]
        )
        state.version += 1
        state.report = summary
        state.save()
    return {**summary, "published": bool(any(predictions.values()))}


def rerank(rows, bonuses):
    from types import SimpleNamespace
    from .behavior import diversify

    items = [
        {
            "smartphone": SimpleNamespace(pk=row[0], brand_id=row[3]),
            "score": round(
                min(
                    100,
                    (row[5] if len(row) > 5 else row[1])
                    + (0 if len(row) > 4 and row[4] < 0 else bonuses.get(row[0], 0)),
                ),
                2,
            ),
            "price": row[2],
        }
        for row in rows
    ]
    items.sort(key=lambda i: (-i["score"], i["price"], i["smartphone"].pk))
    return [i["smartphone"].pk for i in diversify(items)]


def bonuses_for(user):
    return (
        HybridPrediction.objects.filter(
            user=user, trained_at__gte=timezone.now() - timedelta(hours=36)
        )
        .values_list("bonuses", flat=True)
        .first()
        or {}
    )


def apply_bonus(item, bonuses):
    item["content_score"] = item["score"]
    if item["feedback"] < 0:
        return
    change = round(
        min(bonuses.get(str(item["smartphone"].pk), 0), 3, 100 - item["score"]), 2
    )
    if change > 0:
        item["score"] = round(item["score"] + change, 2)
        item["reasons"].append(f"{change:g} امتیاز از انتخاب کاربران با سلیقهٔ مشابه")


@transaction.atomic
def invalidate():
    # Fence a concurrent training run so it cannot republish withdrawn data.
    state, _ = HybridState.objects.select_for_update().get_or_create(pk=1)
    state.version += 1
    state.report = {}
    state.save()
    HybridPrediction.objects.all().delete()
