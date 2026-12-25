import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string
from rest_framework.exceptions import APIException, Throttled

from apps.accounts.models import User, OTPSession


class DeliveryUnavailable(APIException):
    status_code = 503
    default_detail = "OTP delivery failed."


@transaction.atomic
def create_otp_session(user):
    user = User.objects.select_for_update().get(pk=user.pk)
    if not user.is_active:
        raise DeliveryUnavailable()
    recent = timezone.now() - timedelta(minutes=OTPSession.COOLDOWN_MINUTES)
    if (
        user.otp_sessions.filter(created_at__gte=recent).count()
        >= OTPSession.MAX_ATTEMPTS
    ):
        raise Throttled()
    user.otp_sessions.filter(is_used=False).update(is_used=True)
    code = str(100000 + secrets.randbelow(900000))
    session = OTPSession(user=user)
    session.set_otp(code)
    session.save()
    try:
        import_string(settings.OTP_SENDER)(user.phone, code)
    except Exception:
        raise DeliveryUnavailable() from None
    return session.temp_token


@transaction.atomic
def verify_otp(temp_token, otp):
    session = (
        OTPSession.objects.select_for_update().filter(temp_token=temp_token).first()
    )
    if not session or not session.is_valid() or not session.user.is_active:
        return None
    if not session.verify_otp(otp):
        session.otp_verify_attempts += 1
        session.save(update_fields=["otp_verify_attempts"])
        return None
    session.is_used = True
    session.save(update_fields=["is_used"])
    return session.user


def send_webhook(phone, code):
    """Send only to the configured SMS gateway and never follow redirects."""
    import requests

    if (
        not settings.OTP_WEBHOOK_URL.startswith("https://")
        or not settings.OTP_WEBHOOK_TOKEN
    ):
        raise DeliveryUnavailable()
    response = requests.post(
        settings.OTP_WEBHOOK_URL,
        headers={"Authorization": f"Bearer {settings.OTP_WEBHOOK_TOKEN}"},
        json={"phone": phone, "code": code},
        timeout=(3, 5),
        allow_redirects=False,
    )
    if not 200 <= response.status_code < 300:
        raise DeliveryUnavailable()
