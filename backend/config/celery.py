import os
from datetime import timedelta

from celery import Celery
from celery.signals import beat_init

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

PRICE_TASK = "apps.smartphones.tasks.refresh_market"
app.conf.beat_schedule = {
    "refresh-prices": {
        "task": PRICE_TASK,
        "schedule": timedelta(hours=6),
        "options": {"expires": 900},
    }
}


@beat_init.connect
def initial_sync(sender, **kwargs):
    # A new database should not have to wait six hours for its first check.
    if os.getenv("AUTO_IMPORT_PHONES") == "1":
        sender.app.send_task("apps.smartphones.tasks.discover_phones", expires=3600)
    sender.app.send_task(PRICE_TASK, expires=900)


if os.getenv("AUTO_IMPORT_PHONES") == "1":
    app.conf.beat_schedule["discover-phones"] = {
        "task": "apps.smartphones.tasks.discover_phones",
        "schedule": timedelta(days=1),
        "options": {"expires": 3600},
    }
