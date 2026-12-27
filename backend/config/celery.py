import os
from datetime import timedelta

from celery import Celery
from celery.signals import beat_init

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


def market_schedule():
    tasks = {}
    if os.getenv("AUTO_IMPORT_PHONES") == "1":
        tasks["discover-phones"] = {
            "task": "apps.smartphones.tasks.discover_phones",
            "schedule": timedelta(days=1),
            "options": {"expires": 3600},
        }
    tasks["refresh-prices"] = {
        "task": "apps.smartphones.tasks.refresh_market",
        "schedule": timedelta(hours=6),
        "options": {"expires": 900},
    }
    return tasks


app.conf.beat_schedule = {
    **market_schedule(),
    "price-emails": {
        "task": "apps.smartphones.tasks.deliver_price_emails",
        "schedule": timedelta(minutes=2),
        "options": {"expires": 600},
    },
    "train-hybrid": {
        "task": "apps.recommendation.tasks.train_hybrid",
        "schedule": timedelta(days=1),
        "options": {"expires": 3600},
    },
    "expire-interactions": {
        "task": "apps.recommendation.tasks.expire_interactions",
        "schedule": timedelta(days=1),
    },
}


@beat_init.connect
def initial_sync(sender, **kwargs):
    # Queue discovery first so a new installation has phones to price.
    for entry in market_schedule().values():
        sender.app.send_task(entry["task"], **entry["options"])
