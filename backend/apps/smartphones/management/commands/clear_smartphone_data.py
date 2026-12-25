from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.smartphones.models import (
    Smartphone,
    PriceHistory,
    Brand,
    Chipset,
)


class Command(BaseCommand):

    help = "Delete the entire catalog, including real records"


    def add_arguments(self, parser):
        parser.add_argument("--confirm-all", action="store_true")

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if not kwargs["confirm_all"]:
            raise CommandError("This deletes ALL phones, prices, brands and chipsets. Pass --confirm-all to proceed.")

        PriceHistory.objects.all().delete()
        Smartphone.objects.all().delete()
        Chipset.objects.all().delete()
        Brand.objects.all().delete()


        self.stdout.write(
            self.style.SUCCESS(
                "Smartphone data deleted successfully"
            )
        )