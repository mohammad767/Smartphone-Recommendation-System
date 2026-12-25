import logging
from celery import shared_task
from django.core.management.base import CommandError
from django.core.management import call_command


@shared_task(ignore_result=True)
def refresh_prices():
    call_command("sync_prices", apply=True, source="zoomit")


@shared_task(ignore_result=True)
def refresh_market():
    try:
        refresh_prices.run()
    finally:
        try:
            call_command("sync_prices", apply=True, source="torob", pages=3)
        except CommandError as exc:
            logging.getLogger(__name__).warning("Torob unavailable: %s", exc)


@shared_task(ignore_result=True)
def discover_phones():
    call_command("import_smartphones", live=True, pages=1, apply=True)
