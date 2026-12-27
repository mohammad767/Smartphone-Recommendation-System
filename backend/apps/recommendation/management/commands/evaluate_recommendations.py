import json
from django.core.management.base import BaseCommand
from apps.recommendation.evaluation import evaluate


class Command(BaseCommand):
    help = "Evaluate ordered recommendations with 24 hours of follow-up."

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(evaluate()))
