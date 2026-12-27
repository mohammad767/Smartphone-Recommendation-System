"""Shared PostgreSQL limits for SMS, email, JWT and browser login."""

import base64
import io
import math
import secrets
from datetime import timedelta
from ipaddress import ip_address

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from PIL import Image, ImageDraw, ImageFont
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle

from ..models import LoginEvent, OTPSession
from .otp import DeliveryUnavailable

WINDOW = timedelta(minutes=5)
IP_WINDOW = timedelta(minutes=1)
IP_LIMIT = 12


def digest(value):
    return salted_hmac("accounts.login", value, algorithm="sha256").hexdigest()


def client_key(request):
    peer = request.META.get("REMOTE_ADDR") or "127.0.0.1"
    # Only an explicitly trusted ingress may supply an overwritten, single IP.
    if peer in settings.OTP_TRUSTED_PROXIES:
        peer = request.headers.get("X-Real-IP", peer)
    try:
        addr = ip_address(peer)
        peer = str(getattr(addr, "ipv4_mapped", None) or addr)
    except ValueError:
        peer = request.META.get("REMOTE_ADDR", "unknown")
    return digest("ip:" + peer)


def lock(key):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(722, hashtext(%s))", [key])


class OTPThrottle(BaseThrottle):
    @transaction.atomic
    def allow_request(self, request, view):
        ip = client_key(request)
        lock(ip)
        recent = LoginEvent.objects.filter(
            ip_key=ip, created_at__gt=timezone.now() - IP_WINDOW
        )
        hits = list(
            recent.filter(kind="request")
            .order_by("-created_at")
            .values_list("created_at", flat=True)[:IP_LIMIT]
        )
        if len(hits) >= IP_LIMIT:
            self.delay = max(
                1, math.ceil((hits[-1] + IP_WINDOW - timezone.now()).total_seconds())
            )
            if not recent.filter(kind="ip_limit").exists():
                LoginEvent.objects.create(ip_key=ip, kind="ip_limit")
            return False
        LoginEvent.objects.create(ip_key=ip, kind="request")
        return True

    def wait(self):
        return self.delay


def picture(answer):
    image = Image.new("RGB", (192, 64), "#edf6fa")
    draw = ImageDraw.Draw(image)
    rng = secrets.SystemRandom()
    font = ImageFont.load_default(size=38)
    for i, digit in enumerate(answer):
        tile = Image.new("RGBA", (36, 52))
        ImageDraw.Draw(tile).text((7, 4), digit, font=font, fill="#192d50")
        tile = tile.rotate(rng.randint(-19, 19), resample=Image.Resampling.BICUBIC)
        image.paste(tile, (6 + i * 36, rng.randint(0, 12)), tile)
    for _ in range(5):
        draw.line([(x, rng.randrange(64)) for x in range(0, 193, 48)], "#698498", 1)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode()


def captcha(keys, fields, action, now):
    events = LoginEvent.objects.filter(**keys)
    kind = "captcha_" + action
    challenge_id = fields.get("captcha_id")
    if challenge_id:
        previous = events.filter(
            pk=challenge_id, kind=kind, created_at__gt=now - timedelta(minutes=2)
        ).first()
        if previous and previous.challenge_hash:
            expected = previous.challenge_hash
            previous.challenge_hash = ""
            previous.save(update_fields=["challenge_hash"])
            if secrets.compare_digest(
                expected, digest(str(previous.pk) + fields.get("captcha_answer", ""))
            ):
                return None
        LoginEvent.objects.create(kind="captcha_failed", **keys)
    answer = str(10000 + secrets.randbelow(90000))
    challenge = LoginEvent(kind=kind, **keys)
    challenge.challenge_hash = digest(str(challenge.pk) + answer)
    challenge.save()
    return Response(
        {
            "detail": "captcha_required",
            "captcha_id": str(challenge.pk),
            "captcha_image": picture(answer),
        },
        status=403,
        headers={"Cache-Control": "no-store"},
    )


def resend_delay(sends):
    return 30 * 2 ** min(2, sends - 1)


def limited(wait):
    return Response(
        {"detail": "Too many attempts."},
        status=429,
        headers={"Retry-After": str(max(1, math.ceil(wait)))},
    )


@transaction.atomic
def guarded(request, fields, operation):
    """Serialize a destination across resends and both verification endpoints."""
    ip = client_key(request)
    verify = "temp_token" in fields
    if verify:
        session = (
            OTPSession.objects.select_related("user")
            .filter(temp_token=fields["temp_token"])
            .first()
        )
        if not session or not (session.email or session.user_id):
            LoginEvent.objects.create(ip_key=ip, kind="invalid_ticket")
            return Response({"detail": "Invalid OTP"}, status=400)
        target = session.email or session.user.phone
    else:
        target = fields.get("phone") or fields["email"]
    subject = digest("account:" + target)
    lock(subject)
    now = timezone.now()
    history = LoginEvent.objects.filter(subject=subject, created_at__gt=now - WINDOW)
    keys = dict(ip_key=ip, subject=subject)

    def log(kind):
        LoginEvent.objects.create(kind=kind, **keys)

    blocked = history.filter(kind="locked").order_by("-created_at").first()
    if blocked:
        return limited((blocked.created_at + WINDOW - now).total_seconds())
    success = history.filter(kind="verified").order_by("-created_at").first()
    active = history.filter(created_at__gt=success.created_at) if success else history
    failures = active.filter(kind="wrong_code").count()
    sends = active.filter(kind="sent").count()
    if not verify and history.filter(kind="sent").count() >= OTPSession.MAX_ATTEMPTS:
        first = history.filter(kind="sent").earliest("created_at")
        log("send_limit")
        return limited((first.created_at + WINDOW - now).total_seconds())
    if not verify and sends:
        last = active.filter(kind="sent").latest("created_at")
        delay = resend_delay(sends)
        remaining = delay - (now - last.created_at).total_seconds()
        if remaining > 0:
            log("resend_limit")
            return limited(remaining)
    if verify:
        session = OTPSession.objects.filter(pk=session.pk).first()
    if verify and (not session or not session.is_valid()):
        log("invalid_ticket")
        return Response({"detail": "Invalid OTP"}, status=400)
    repeated = not verify and (
        sends >= 2
        or LoginEvent.objects.filter(
            ip_key=ip, kind="sent", created_at__gt=now - WINDOW
        ).count()
        >= 6
    )
    if failures >= 2 or repeated:
        challenge = captcha(keys, fields, "verify" if verify else "send", now)
        if challenge is not None:
            return challenge
    try:
        response = operation()
    except DeliveryUnavailable as exc:
        # The nested issue transaction has already rolled back the OTP.
        log("delivery_failed")
        return Response({"detail": exc.detail}, status=exc.status_code)
    except Throttled as exc:
        log("send_limit")
        return limited(exc.wait)
    if response.status_code == 200:
        log("verified" if verify else "sent")
        if not verify:
            response["X-OTP-Resend-After"] = str(resend_delay(sends + 1))
    elif verify and response.status_code == 400:
        log("wrong_code")
        if failures + 1 >= OTPSession.MAX_ATTEMPTS:
            log("locked")
            return limited(WINDOW.total_seconds())
    return response
