from time import sleep

from django.core.management.base import BaseCommand, CommandError
from requests import RequestException

from apps.smartphones.digikala import discover, quote
from apps.smartphones import zoomit
from apps.smartphones.services import record
from apps.smartphones.models import Smartphone


class Command(BaseCommand):
    help = "Check Zoomit or Digikala prices in toman. No writes unless --apply is provided."

    def add_arguments(self, parser):
        parser.add_argument("--phone", type=int)
        parser.add_argument(
            "--source", choices=["zoomit", "digikala"], default="zoomit"
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--discover", action="store_true")
        mode.add_argument("--apply", action="store_true")

    def handle(self, *args, **opts):
        phones = Smartphone.objects.select_related("brand").order_by("pk")
        if opts["phone"] is not None:
            phones = phones.filter(pk=opts["phone"])
        if not opts["discover"] and opts["source"] == "digikala":
            phones = phones.filter(digikala_id__gt=0)
        if not phones.exists():
            raise CommandError(
                "No matching phones. Use --discover and assign digikala_id in admin."
            )
        failures = 0
        for index, phone in enumerate(phones):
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
                if opts["source"] == "zoomit":
                    amount = zoomit.quote(phone)
                    url = zoomit.url(phone)
                else:
                    amount = quote(phone)
                    url = f"https://www.digikala.com/product/dkp-{phone.digikala_id}/"
                result = record(phone, amount, url) if opts["apply"] else "preview"
                self.stdout.write(f"{phone.pk} {phone.name}: {amount} toman ({result})")
            except zoomit.Unavailable as exc:
                self.stdout.write(f"{phone.pk} {phone.name}: skipped ({exc})")
            except (RequestException, ValueError, Smartphone.DoesNotExist) as exc:
                failures += 1
                self.stderr.write(f"{phone.pk}: {exc}")
                if isinstance(exc, RequestException) or str(exc) in (
                    "HTTP 403",
                    "HTTP 429",
                ):
                    break
        if failures:
            raise CommandError(
                f"{failures} lookup(s) failed. Check output before retrying."
            )
