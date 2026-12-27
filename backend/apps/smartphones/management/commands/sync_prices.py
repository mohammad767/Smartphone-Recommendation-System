from time import sleep
from config.observability import event
from django.utils import timezone

from django.core.management.base import BaseCommand, CommandError
from requests import RequestException

from apps.smartphones.listings import sync_listing, URLS
from apps.smartphones.digikala import discover
from apps.smartphones.services import check_price, sync_lock
from apps.smartphones.price_http import AccessLimited
from apps.smartphones.models import Smartphone, SyncRun


class TemporarySyncError(CommandError):
    """The failed or still-unchecked phones, or None for a listing source."""

    def __init__(self, message, pending=None):
        super().__init__(message)
        self.pending = pending


class Command(BaseCommand):
    help = "Check catalog prices in toman. No writes unless --apply is provided."

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group()
        target.add_argument("--phone", type=int)
        target.add_argument("--phone-ids", nargs="+", type=int)
        parser.add_argument(
            "--pages", type=int, default=1, help="Torob listing pages (1-5)"
        )
        parser.add_argument(
            "--source", choices=["zoomit", "digikala", *URLS], default="zoomit"
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--discover", action="store_true")
        mode.add_argument("--apply", action="store_true")

    def handle(self, *args, **opts):
        if not 1 <= opts["pages"] <= 5 or (
            opts["pages"] != 1 and opts["source"] != "torob"
        ):
            raise CommandError("Only Torob supports multiple pages (1-5).")
        if opts["apply"]:
            with sync_lock() as acquired:
                if not acquired:
                    raise CommandError("Another price sync is running.")
                run = SyncRun.objects.create(source=opts["source"])
                try:
                    self.run_checks(opts)
                    run.status = "success"
                except Exception:
                    run.status = "failed"
                    raise
                finally:
                    run.finished_at = timezone.now()
                    run.save(update_fields=["finished_at", "status"])
                    event(
                        "price_sync",
                        run_id=run.pk,
                        source=run.source,
                        status=run.status,
                        seconds=round(
                            (run.finished_at - run.started_at).total_seconds(), 2
                        ),
                    )
        else:
            self.run_checks(opts)

    def run_checks(self, opts):
        phones = Smartphone.objects.select_related("brand").order_by("pk")
        if opts["phone"] is not None:
            phones = phones.filter(pk=opts["phone"])
        if opts["phone_ids"] is not None:
            phones = phones.filter(pk__in=opts["phone_ids"])
        if not opts["discover"] and opts["source"] == "digikala":
            phones = phones.filter(digikala_id__gt=0)
        if not phones.exists():
            if opts["phone"] is None and opts["source"] == "zoomit":
                self.stdout.write("No phones in catalog yet.")
                return
            raise CommandError(
                "No matching phones. Use --discover and assign digikala_id in admin."
            )
        if opts["source"] in URLS:
            if opts["discover"]:
                raise CommandError("Discovery only supports Digikala")
            try:
                count = sync_listing(
                    opts["source"], phones, opts["apply"], opts["pages"]
                )
            except RequestException as exc:
                raise TemporarySyncError(type(exc).__name__) from None
            except ValueError as exc:
                raise CommandError(str(exc)) from None
            self.stdout.write(f"{count} matched offers")
            return
        failures = 0
        pending = []
        consecutive = 0
        for index, phone in enumerate(phones.iterator(chunk_size=100)):
            if index:
                sleep(1)
            try:
                if opts["discover"]:
                    candidates = discover(phone)
                    self.stdout.write(
                        f"{phone.pk} {phone.name}: {len(candidates)} candidates"
                    )
                    for item in candidates:
                        self.stdout.write(f"{item['id']} {item['title_en']}")
                    continue
                result = check_price(phone, opts["source"], apply=opts["apply"])
                self.stdout.write(f"{phone.pk} {phone.name}: {result}")
                consecutive = 0
            except (RequestException, ValueError, Smartphone.DoesNotExist) as exc:
                failures += 1
                reason = (
                    type(exc).__name__
                    if isinstance(exc, RequestException)
                    else str(exc)
                )
                self.stderr.write(f"{phone.pk}: {reason}")
                if isinstance(exc, AccessLimited):
                    raise CommandError(reason) from None
                if isinstance(exc, RequestException):
                    pending.append(phone.pk)
                    consecutive += 1
                    if consecutive >= 3:
                        pending.extend(
                            phones.filter(pk__gt=phone.pk).values_list("pk", flat=True)
                        )
                        break
                else:
                    consecutive = 0
        if pending:
            raise TemporarySyncError(f"{len(pending)} price checks pending", pending)
        if failures:
            raise CommandError(
                f"{failures} lookup(s) failed. Check output before retrying."
            )
