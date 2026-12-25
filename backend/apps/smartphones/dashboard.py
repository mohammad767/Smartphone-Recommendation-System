from datetime import timedelta
from django.contrib import admin
from django.db.models import Count, Max, OuterRef, Subquery
from django.shortcuts import render
from django.utils import timezone
from .models import Smartphone, PhoneVariant, PriceCheck, PriceHistory, SyncRun
from .merchants import SOURCES
from .models import DiscoveryRun, PriceRejection
from .catalog import verified_catalog, fresh_offers


@admin.site.admin_view
def dashboard(request):
    cutoff = timezone.now() - timedelta(days=1)
    runs = SyncRun.objects.order_by("-started_at")
    sources = {
        name: dict(
            name=name,
            offers=0,
            last=None,
            run=runs.filter(source="zoomit" if name in SOURCES else name).first(),
        )
        for name in ("zoomit", "torob", "digikala", "technolife", *SOURCES)
    }
    latest = PriceHistory.objects.filter(smartphone=OuterRef("smartphone_id")).order_by(
        "-created_at", "-pk"
    )
    primary = PriceCheck.objects.filter(
        status="available",
        checked_at__gte=cutoff,
        verified_price_id=Subquery(latest.values("pk")[:1]),
    )
    for rows in (primary, fresh_offers()):
        for group in (
            rows.order_by()
            .values("source")
            .annotate(n=Count("pk"), last=Max("checked_at"))
        ):
            item = sources.get(group["source"])
            if item:
                item["offers"] += group["n"]
                item["last"] = max(item["last"] or group["last"], group["last"])
    phones = Smartphone.objects.count()
    active = verified_catalog().count()
    return render(
        request,
        "smartphones/dashboard.html",
        {
            "phones": phones,
            "active": active,
            "percent": round(active * 100 / phones) if phones else 0,
            "variants": PhoneVariant.objects.count(),
            "offers": sum(x["offers"] for x in sources.values()),
            "sources": sources.values(),
            "runs": runs[:12],
            "discoveries": DiscoveryRun.objects.order_by("-started_at")[:7],
            "rejected": PriceRejection.objects.select_related(
                "variant__smartphone"
            ).order_by("-checked_at")[:30],
            "reasons": PriceCheck.objects.exclude(
                smartphone_id__in=verified_catalog().values("pk")
            )
            .values("status", "reason")
            .annotate(n=Count("pk"))
            .order_by("-n"),
            "issues": PriceCheck.objects.exclude(status="available")
            .select_related("smartphone")
            .order_by("-checked_at")[:30],
        },
    )
