from django.core.management.base import BaseCommand
from django.db import transaction

from apps.smartphones.benchmarks import BENCHMARKS
from apps.smartphones.models import Chipset

# Only replace the exact old demo values, never custom measurements.
DEMO = {
    "Apple A19 Pro": (1800000, 9000),
    "Snapdragon 8 Elite": (2100000, 9500),
    "Google Tensor G5": (1400000, 7000),
}


class Command(BaseCommand):
    help = "Preview Geekbench 6 import and rescore matching phones with --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        chips = Chipset.objects.select_for_update().filter(name__in=BENCHMARKS)
        count = 0
        for chip in chips:
            demo = DEMO.get(chip.name) == (chip.antutu_score, chip.geekbench_multi)
            if (
                chip.geekbench_single
                or (chip.geekbench_multi and not demo)
                or chip.benchmark_url
            ):
                continue
            if demo:
                chip.antutu_score = None
            for key, value in BENCHMARKS[chip.name].items():
                setattr(chip, key, value)
            if opts["apply"]:
                chip.save()
            count += 1
        self.stdout.write(
            f'{"Imported" if opts["apply"] else "Preview"}: {count} chipsets'
        )
