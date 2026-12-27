import logging
from celery import shared_task
from django.db import OperationalError
from django.core.management.base import CommandError
from django.core.management import call_command
from .management.commands.import_smartphones import TemporaryImportError
from .management.commands.sync_prices import TemporarySyncError


@shared_task(ignore_result=True)
def refresh_prices():
    call_command("sync_prices", apply=True, source="zoomit")


@shared_task(
    ignore_result=True,
    bind=True,
    autoretry_for=(OperationalError,),
    retry_backoff=60,
    retry_jitter=False,
    max_retries=3,
)
def refresh_market(self, *, zoomit_ids=None, torob=True, zoomit_failed=False):
    # None starts the full catalog. An empty list skips a completed source.
    pending = []
    retry_torob = False
    try:
        if zoomit_ids is None:
            refresh_prices.run()
        elif zoomit_ids:
            call_command(
                "sync_prices", apply=True, source="zoomit", phone_ids=zoomit_ids
            )
    except TemporarySyncError as exc:
        pending = exc.pending
    except CommandError as exc:
        # A non-retryable Zoomit failure must not cancel an independent Torob retry.
        logging.getLogger(__name__).warning("Zoomit unavailable: %s", exc)
        zoomit_failed = True
    finally:
        if torob:
            try:
                call_command("sync_prices", apply=True, source="torob", pages=3)
            except TemporarySyncError:
                retry_torob = True
            except CommandError as exc:
                logging.getLogger(__name__).warning("Torob unavailable: %s", exc)
    if pending or retry_torob:
        raise self.retry(
            kwargs={
                "zoomit_ids": pending,
                "torob": retry_torob,
                "zoomit_failed": zoomit_failed,
            },
            countdown=60 * 2**self.request.retries,
            expires=900,
            exc=TemporarySyncError(
                f"Zoomit pending: {len(pending)}, Torob pending: {retry_torob}"
            ),
        )
    if zoomit_failed:
        raise CommandError("Zoomit sync failed. Check output before retrying.")


@shared_task(
    ignore_result=True,
    autoretry_for=(TemporaryImportError, OperationalError),
    retry_kwargs={"max_retries": 2, "countdown": 300},
)
def discover_phones():
    call_command("import_smartphones", live=True, include_newest=True, apply=True)


@shared_task(ignore_result=True)
def deliver_price_emails():
    from .alert_email import dispatch

    return dispatch()
