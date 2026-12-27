"""A notification is the durable outbox. No SMTP inside price sync transactions."""

from datetime import timedelta
from smtplib import SMTPResponseException, SMTPException

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from .models import PriceNotification


def eligible(user):
    # Only email-only accounts authenticated via email OTP own a verified address.
    return bool(user.is_active and user.email and user.phone is None)


def configured():
    return bool(settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL)


@transaction.atomic
def claim():
    now = timezone.now()
    row = (
        PriceNotification.objects.select_for_update(skip_locked=True, of=("self",))
        .filter(email_status="pending", next_attempt__lte=now)
        .select_related("alert__user", "alert__variant__smartphone")
        .order_by("next_attempt", "id")
        .first()
    )
    if not row:
        return None
    row.email_attempts += 1
    row.email_status = "sending"
    row.next_attempt = now + timedelta(minutes=10)
    row.save(update_fields=["email_status", "email_attempts", "next_attempt"])
    return row


def deliver(row):
    alert = row.alert
    target = alert.user
    variant = alert.variant
    if (
        not alert.email_enabled
        or not eligible(target)
        or row.sent_at < timezone.now() - timedelta(hours=24)
    ):
        return "cancelled"
    body = (
        f"{variant.smartphone.name} · رم {variant.ram_gb} و حافظهٔ {variant.storage_gb} گیگابایت\n"
        f"قیمت ثبت‌شده در {timezone.localtime(row.sent_at):%Y-%m-%d %H:%M} برابر {row.price:,} تومان بود.\n"
        f"قیمت هدف شما {alert.target_price:,} تومان است.\n"
        "پیش از خرید، موجودی و قیمت روز را در بخش هشدارهای گوشی‌یار بررسی کنید."
    )
    try:
        sent = send_mail(
            "گوشی‌یار | قیمت به هدف شما رسید",
            body,
            settings.DEFAULT_FROM_EMAIL,
            [target.email],
        )
        return "sent" if sent else "failed"
    except (SMTPResponseException, ConnectionRefusedError) as error:
        # Retry explicit temporary refusals only. Ambiguous SMTP outcomes may
        # already have delivered a message and should not be sent a second time.
        temporary = (
            isinstance(error, ConnectionRefusedError) or 400 <= error.smtp_code < 500
        )
        return "pending" if temporary and row.email_attempts < 3 else "failed"
    except (SMTPException, OSError, ValueError):
        return "uncertain"


def dispatch(limit=25):
    if not configured():
        return 0
    PriceNotification.objects.filter(
        email_status="sending", next_attempt__lte=timezone.now()
    ).update(email_status="uncertain")
    count = 0
    for _ in range(limit):
        row = claim()
        if row is None:
            break
        status = deliver(row)
        now = timezone.now()
        PriceNotification.objects.filter(pk=row.pk, email_status="sending").update(
            email_status=status,
            email_sent_at=now if status == "sent" else None,
            next_attempt=(
                now + timedelta(minutes=5 * row.email_attempts)
                if status == "pending"
                else None
            ),
        )
        count += int(status == "sent")
    return count
