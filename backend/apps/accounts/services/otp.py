import secrets
import uuid
import math
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import connection, transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.module_loading import import_string
from rest_framework.exceptions import APIException, Throttled

from apps.accounts.models import User, OTPSession
from .email_delivery import configuration_error, diagnostic

logger = logging.getLogger("phones")


class DeliveryUnavailable(APIException):
    status_code = 503
    default_detail = "OTP delivery failed."


@transaction.atomic
def create_otp_session(user):
    user = User.objects.select_for_update().get(pk=user.pk)
    if not user.is_active:
        raise DeliveryUnavailable()
    return issue(
        user.otp_sessions,
        OTPSession(user=user),
        lambda code: import_string(settings.OTP_SENDER)(user.phone, code),
    )


@transaction.atomic
def request_email_otp(email):
    if configuration_error():
        raise DeliveryUnavailable()
    # Serialize concurrent requests even before an account exists.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(721, hashtext(%s))", [email])
    if User.objects.filter(
        phone__isnull=True, email__iexact=email, is_active=False
    ).exists():
        return uuid.uuid4()

    def deliver(code):
        sent = send_mail(
            "کد ورود به گوشی‌یار",
            f"کد یک‌بارمصرف شما برای ورود یا ثبت‌نام در گوشی‌یار\n\n{code}\n\n"
            f"اعتبار کد {OTPSession.OTP_EXPIRY_MINUTES} دقیقه است. این کد را در اختیار دیگران نگذارید."
            " اگر درخواست ورود نداده‌اید، این پیام را نادیده بگیرید.",
            settings.DEFAULT_FROM_EMAIL,
            [email],
            fail_silently=False,
            html_message=render_to_string(
                "accounts/code.html",
                {"code": code, "minutes": OTPSession.OTP_EXPIRY_MINUTES},
            ),
        )
        if sent != 1:
            raise DeliveryUnavailable()

    return issue(
        OTPSession.objects.filter(email=email), OTPSession(email=email), deliver
    )


def issue(sessions, session, deliver):
    now = timezone.now()
    period = timedelta(minutes=OTPSession.COOLDOWN_MINUTES)
    recent = list(
        sessions.filter(created_at__gt=now - period).values_list(
            "created_at", "is_used"
        )[: OTPSession.MAX_ATTEMPTS]
    )
    if len(recent) >= OTPSession.MAX_ATTEMPTS:
        raise Throttled(wait=math.ceil((recent[-1][0] + period - now).total_seconds()))
    if session.email and recent and not recent[0][1]:
        wait = 30 - (now - recent[0][0]).total_seconds()
        if wait > 0:
            raise Throttled(wait=math.ceil(wait))
    sessions.filter(is_used=False).update(is_used=True)
    code = str(100000 + secrets.randbelow(900000))
    session.set_otp(code)
    session.save()
    try:
        deliver(code)
    except Exception as exc:
        if session.email:
            logger.warning("Email OTP delivery failed. %s", diagnostic(exc))
        raise DeliveryUnavailable() from None
    return session.temp_token


@transaction.atomic
def verify_otp(temp_token, otp):
    session = (
        OTPSession.objects.select_for_update().filter(temp_token=temp_token).first()
    )
    if not session or not session.is_valid():
        return None
    if not session.verify_otp(otp):
        session.otp_verify_attempts += 1
        session.save(update_fields=["otp_verify_attempts"])
        return None
    if session.email:
        # Never use an unverified profile contact address as a login credential.
        user = User.objects.filter(
            phone__isnull=True, email__iexact=session.email
        ).first()
        if user is None:
            user = User.objects.create_user(email=session.email)
        session.user = user
    session.is_used = True
    session.save(update_fields=["is_used", "user"])
    return session.user if session.user and session.user.is_active else None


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
