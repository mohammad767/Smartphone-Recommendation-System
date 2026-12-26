"""Transparent multi-criteria ranking. Prices are in toman for the selected variant."""

from copy import copy
from statistics import median

from apps.smartphones.models import Favorite, Smartphone
from .models import Feedback
from .price_filter import filter_by_price
from .scoring import get_phone_scores, selfie_mp

LABELS = {
    "performance": "عملکرد",
    "camera": "دوربین",
    "battery": "باتری",
    "display": "نمایشگر",
}


def personalized_weights(preference, user):
    weights = {k: getattr(preference, k + "_weight") for k in LABELS}
    votes = {}
    favorites = set()
    if user is not None:
        votes = dict(
            Feedback.objects.filter(user=user).values_list("smartphone_id", "vote")
        )
        favorites = set(
            Favorite.objects.filter(user=user).values_list("smartphone_id", flat=True)
        )
        # Learn which attributes stand out on liked versus disliked models.
        # Explicit votes override favorites. A zero priority always stays zero.
        shifts = dict.fromkeys(weights, 0)
        total = 0
        for phone in Smartphone.objects.filter(pk__in=favorites.union(votes)):
            signal = votes.get(phone.pk, 0.5)
            scores = get_phone_scores(phone)
            avg = sum(scores.values()) / len(scores)
            for k, score in scores.items():
                shifts[k] += signal * (score - avg)
            total += abs(signal)
        for k in weights:
            delta = max(-0.15, min(0.15, shifts[k] / (100 * max(1, total))))
            weights[k] *= 1 + delta
    total_weight = sum(weights.values())
    return (
        ({k: w / total_weight for k, w in weights.items()} if total_weight else {}),
        votes,
        favorites,
    )


def evidence(phone, weights):
    chip = phone.chipset
    benchmark = bool(
        chip.antutu_score or (chip.geekbench_single and chip.geekbench_multi)
    )
    # Coverage of inputs, not a probability that the phone will satisfy the buyer.
    coverage = {
        "performance": 1 if benchmark else 0.45,
        "display": 1,
        "camera": 0.6 if selfie_mp(phone) else 0.4,
        "battery": 1 if phone.fast_charging_w else 0.75,
    }
    notes = []
    if weights["performance"] and not benchmark:
        notes.append(
            "عملکرد بر اساس سخت‌افزار تخمین زده شده و بنچمارک کامل در دسترس نیست."
        )
    if weights["camera"]:
        notes.append(
            "امتیاز دوربین بر پایهٔ وضوح تصویر است. کیفیت عکس در نور کم سنجیده نشده است."
        )
    if weights["battery"] and not phone.fast_charging_w:
        notes.append("توان شارژ مشخص نیست و امتیاز باتری فقط از ظرفیت به دست آمده است.")
    return round(100 * sum(coverage[k] * w for k, w in weights.items())), notes


def match(phone, preference, weights, votes, favorites):
    scores = get_phone_scores(phone)
    contributions = {k: v * weights[k] for k, v in scores.items()}
    quality = sum(contributions.values())
    bonus = 10 if phone.brand_id == preference.preferred_brand_id else 0
    vote = votes.get(phone.pk, 0)
    adjustment = 5 * vote if vote else (2 if phone.pk in favorites else 0)
    final = max(0, min(100, quality + bonus + adjustment))
    features = {
        "performance": f"{phone.chipset.name}، رم {phone.ram_gb} گیگابایت",
        "battery": f"{phone.battery_mah:,} میلی‌آمپرساعت",
        "camera": f"دوربین اصلی {phone.main_camera_mp} مگاپیکسل",
        "display": f"{phone.display_type.replace('_', ' ')}، {phone.display_refresh_hz} هرتز",
    }
    priorities = sorted(
        (k for k in scores if weights[k]), key=contributions.get, reverse=True
    )
    reasons = [
        f"{LABELS[k]} با وزن {round(weights[k]*100)}٪ و امتیاز {round(scores[k])} از ۱۰۰ ({features[k]})"
        for k in priorities[:2]
    ]
    if bonus:
        reasons.append("۱۰ امتیاز برای برند دلخواه شما")
    if adjustment:
        reasons.append(f"{adjustment:+d} امتیاز بر اساس بازخورد یا علاقه‌مندی شما")
    coverage, caveats = evidence(phone, weights)
    if len(priorities) > 1:
        weak = min(priorities, key=scores.get)
        if scores[weak] < quality - 10:
            caveats.insert(
                0,
                f"{LABELS[weak]} با امتیاز {round(scores[weak])} از میانگین اولویت‌های شما پایین‌تر است.",
            )
    millions = phone.latest_price / 1_000_000
    return dict(
        smartphone=phone,
        latest_price=phone.latest_price,
        source_url=phone.source_url,
        priced_at=phone.priced_at,
        score=round(final, 2),
        breakdown=scores,
        value_score=round(final / millions, 4),
        performance_per_million=round(scores["performance"] / millions, 4),
        quality=quality,
        coverage=coverage,
        reasons=reasons,
        caveats=caveats,
        feedback=vote,
    )


def report(
    preference, *, available_only=False, user=None, stretch=False, sourced_only=False
):
    weights, votes, favorites = personalized_weights(preference, user)
    search = copy(preference)
    cap = preference.max_price
    if stretch and cap:
        search.max_price = min(cap * 110 // 100, 2**63 - 1)
    items, extra = [], []
    if weights:
        for phone in filter_by_price(search, available_only=available_only):
            if not phone.latest_price or (sourced_only and not phone.source_url):
                continue
            result = match(phone, preference, weights, votes, favorites)
            (extra if cap and phone.latest_price > cap else items).append(result)

    def order(item):
        return (-item["score"], item["latest_price"], item["smartphone"].pk)

    items.sort(key=order)
    extra.sort(key=order)
    # Compare hardware utility per toman to the in-budget median. Brand and
    # personal bonuses cannot inflate the value index. Median efficiency = 50.
    pool = items or extra
    baseline = median(r["quality"] / r["latest_price"] for r in pool) if pool else 0
    for item in items + extra:
        efficiency = item["quality"] / item["latest_price"]
        item["value_index"] = (
            round(100 * efficiency / (efficiency + baseline), 2)
            if efficiency + baseline
            else 0
        )
        item["balanced_score"] = round(
            0.75 * item["score"] + 0.25 * item["value_index"], 2
        )
    picks = {}
    if items:
        best = items[0]
        picks["best"] = best
        cheaper = [r for r in items if r["latest_price"] < best["latest_price"]]
        if cheaper:
            picks["cheaper"] = max(cheaper, key=lambda r: r["balanced_score"])
        preferred = next(
            (
                r
                for r in items
                if r["smartphone"].brand_id == preference.preferred_brand_id
            ),
            None,
        )
        if preferred:
            picks["preferred"] = preferred
    if extra and (not items or extra[0]["score"] > items[0]["score"]):
        picks["stretch"] = extra[0]
    return items, picks, {k: round(v * 100, 2) for k, v in weights.items()}


def rank_phones(user_preference, *, available_only=False):
    return report(user_preference, available_only=available_only)[0]
