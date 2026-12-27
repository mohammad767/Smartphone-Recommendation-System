from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Count
from django.utils import timezone

from apps.accounts.models import LoginEvent


class Command(BaseCommand):
    help = "Summarize suspicious OTP activity over the last 24 hours."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune",
            action="store_true",
            help="Delete login events older than 30 days.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        events = LoginEvent.objects.filter(
            created_at__gte=now - timedelta(days=1)
        ).exclude(kind__in=("request", "sent", "verified"))
        self.stdout.write("event  count  distinct_ips")
        for row in (
            events.values("kind")
            .annotate(total=Count("pk"), ips=Count("ip_key", distinct=True))
            .order_by("-total", "kind")
        ):
            self.stdout.write(f"{row['kind']}  {row['total']}  {row['ips']}")
        if options["prune"]:
            removed, _ = LoginEvent.objects.filter(
                created_at__lt=now - timedelta(days=30)
            ).delete()
            self.stdout.write(f"Deleted {removed} old events.")
