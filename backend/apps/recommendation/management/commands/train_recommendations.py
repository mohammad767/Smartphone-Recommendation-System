import json
from django.core.management.base import BaseCommand
from apps.recommendation.training import train


class Command(BaseCommand):
    help = "Compare neighbors and BPR with the content ranker on a temporal holdout."

    def add_arguments(self, parser):
        parser.add_argument(
            "--publish",
            action="store_true",
            help="Publish only a qualified winner or disable stale bonuses",
        )

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(train(publish=options["publish"])))
