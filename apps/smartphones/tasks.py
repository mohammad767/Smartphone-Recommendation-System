from celery import shared_task
from django.core.management import call_command


@shared_task(ignore_result=True)
def refresh_prices():
    call_command("sync_prices", apply=True, source="zoomit")


@shared_task(ignore_result=True)
def discover_phones():
    call_command("import_smartphones", live=True, pages=1, apply=True)
