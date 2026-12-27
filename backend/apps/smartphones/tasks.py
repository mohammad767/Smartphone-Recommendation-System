import logging
from celery import shared_task
from django.db import OperationalError
from django.core.management.base import CommandError
from django.core.management import call_command
from .management.commands.import_smartphones import TemporaryImportError


@shared_task(ignore_result=True)
def refresh_prices():
    call_command("sync_prices", apply=True, source="zoomit")


@shared_task(
    ignore_result=True,
    autoretry_for=(OperationalError,),
    retry_backoff=60,
    retry_jitter=False,
    max_retries=3,
)
def refresh_market():
    try:
        refresh_prices.run()
    finally:
        try:
            call_command("sync_prices", apply=True, source="torob", pages=3)
        except CommandError as exc:
            logging.getLogger(__name__).warning("Torob unavailable: %s", exc)


@shared_task(
    ignore_result=True,
    autoretry_for=(TemporaryImportError, OperationalError),
    retry_kwargs={"max_retries": 2, "countdown": 300},
)
def discover_phones():
    call_command("import_smartphones", live=True, include_newest=True, apply=True)
