import re
import base64
from unittest.mock import patch
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient, APITransactionTestCase
from .models import LoginEvent, OTPSession, User


@override_settings(
    OTP_SENDER=None,
    EMAIL_HOST="smtp.test",
    DEFAULT_FROM_EMAIL="app@example.org",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class EmailLoginTests(APITestCase):
    url = "/auth/request-otp/"
    address = "buyer@example.org"

    def setUp(self):
        cache.delete("throttle_anon_127.0.0.1")
        self.addCleanup(cache.delete, "throttle_anon_127.0.0.1")

    def ticket(self):
        result = self.client.post(self.url, {"email": " Buyer@Example.ORG "})
        self.assertEqual(result.status_code, 200)
        message = mail.outbox[-1]
        self.assertEqual(message.to, [self.address])
        code = re.search(r"\b[0-9]{6}\b", message.body)[0]
        self.assertEqual(set(result.json()), {"temp_token"})
        self.assertIn(code, message.alternatives[0].content)
        self.assertEqual(message.alternatives[0].mimetype, "text/html")
        return {**result.json(), "otp": code}

    def test_create_after_verification_and_reuse_across_session_and_jwt(self):
        payload = self.ticket()
        self.assertFalse(User.objects.exists())
        self.assertNotEqual(OTPSession.objects.get().otp_code_hash, payload["otp"])
        c = APIClient(enforce_csrf_checks=True)
        csrf = c.get("/auth/session/").json()["csrf"]
        self.assertEqual(c.post("/auth/session/", payload).status_code, 403)
        signed = c.post("/auth/session/", payload, HTTP_X_CSRFTOKEN=csrf).json()
        self.assertEqual(signed["user"]["email"], self.address)
        self.assertIsNone(signed["user"]["phone"])
        self.assertFalse(User.objects.get().has_usable_password())
        self.assertEqual(
            self.client.post("/auth/verify-otp/", payload).status_code, 400
        )
        pair = self.client.post("/auth/verify-otp/", self.ticket()).json()
        self.assertEqual(pair["user"]["id"], signed["user"]["id"])
        self.assertEqual(User.objects.count(), 1)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + pair["access"])
        self.assertEqual(
            self.client.patch(
                "/auth/profile/", {"email": "new@example.org"}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.patch(
                "/auth/profile/", {"email": None}, format="json"
            ).status_code,
            400,
        )

    def test_contact_email_never_logs_into_a_phone_account(self):
        phone = User.objects.create_user(
            "09122111111", email=self.address, is_staff=True
        )
        pair = self.client.post("/auth/verify-otp/", self.ticket()).json()
        self.assertNotEqual(pair["user"]["id"], phone.pk)
        self.assertFalse(pair["user"]["is_staff"])

    def test_invalid_identifier(self):
        for body in [
            {},
            {"email": "bad"},
            {"email": self.address, "phone": "09122111111"},
        ]:
            self.assertEqual(self.client.post(self.url, body).status_code, 400)

    def advance(self, seconds):
        from django.db.models import F

        delta = timedelta(seconds=seconds)
        LoginEvent.objects.update(created_at=F("created_at") - delta)
        OTPSession.objects.update(
            created_at=F("created_at") - delta, expires_at=F("expires_at") - delta
        )

    def solve(self, url, payload, **headers):
        from .services.login_guard import picture

        with patch(
            "apps.accounts.services.login_guard.picture", wraps=picture
        ) as render:
            result = self.client.post(url, payload, **headers)
        self.assertEqual(result.status_code, 403)
        data = result.json()
        self.assertTrue(base64.b64decode(data["captcha_image"]).startswith(b"\x89PNG"))
        return {
            **payload,
            "captcha_id": data["captcha_id"],
            "captcha_answer": render.call_args.args[0],
        }

    def test_superseded_expired(self):
        first = self.ticket()
        self.assertEqual(
            self.client.post(self.url, {"email": self.address}).status_code, 429
        )
        self.assertEqual(len(mail.outbox), 1)
        self.advance(31)
        second = self.ticket()
        verify = "/auth/verify-otp/"
        self.assertEqual(self.client.post(verify, first).status_code, 400)
        self.advance(121)
        self.assertEqual(self.client.post(verify, second).status_code, 400)

    def test_lock_across_resend_browser_jwt_and_ip(self):
        verify = "/auth/verify-otp/"
        browser = "/auth/session/"
        bad = {**self.ticket(), "otp": "000000"}
        self.assertEqual(self.client.post(verify, bad).status_code, 400)
        self.advance(31)
        second = self.ticket()
        bad = {**second, "otp": "000000"}
        self.assertEqual(self.client.post(browser, bad).status_code, 400)
        proof = self.solve(verify, bad)
        self.assertEqual(self.client.post(verify, proof).status_code, 400)
        proof = self.solve(browser, proof)
        result = self.client.post(browser, proof)
        self.assertEqual(result.status_code, 429)
        self.assertEqual(result["Retry-After"], "300")
        self.assertEqual(
            self.client.post(verify, second, REMOTE_ADDR="192.0.2.1").status_code, 429
        )
        self.assertEqual(
            self.client.post(
                self.url, {"email": self.address}, REMOTE_ADDR="192.0.2.2"
            ).status_code,
            429,
        )
        self.assertFalse(User.objects.exists())
        self.assertEqual(LoginEvent.objects.filter(kind="locked").count(), 1)
        self.advance(301)
        self.ticket()

    def test_rate_limit_and_inactive(self):
        User.objects.create_user(email=self.address, is_active=False)
        self.client.post(self.url, {"email": self.address})
        self.assertFalse(mail.outbox)
        self.advance(301)
        User.objects.update(is_active=True)
        body = {"email": self.address}
        for index, wait in enumerate([30, 60, 120, 120]):
            payload = self.solve(self.url, body) if index >= 2 else body
            result = self.client.post(self.url, payload)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(int(result["X-OTP-Resend-After"]), wait)
            limited = self.client.post(self.url, body)
            self.assertEqual(limited.status_code, 429)
            if index < 3:
                self.assertIn(int(limited["Retry-After"]), range(wait - 2, wait + 1))
                self.advance(wait + 1)
        self.assertEqual(len(mail.outbox), 4)

    def test_captcha_wrong_expired_and_success(self):
        verify = "/auth/verify-otp/"
        ticket = self.ticket()
        for _ in range(2):
            self.client.post(verify, {**ticket, "otp": "000000"})
        proof = self.solve(verify, ticket)
        self.assertEqual(
            self.client.post(verify, {**proof, "captcha_answer": "00000"}).status_code,
            403,
        )
        proof = self.solve(verify, proof)
        LoginEvent.objects.filter(kind="captcha_verify").update(
            created_at=timezone.now() - timedelta(seconds=121)
        )
        proof = self.solve(verify, proof)
        self.assertEqual(self.client.post(verify, proof).status_code, 200)
        self.assertFalse(
            LoginEvent.objects.filter(subject__contains=self.address).exists()
        )

    def test_security_report(self):
        from io import StringIO
        from django.core.management import call_command

        old = LoginEvent.objects.create(ip_key="old", kind="request")
        self.advance(31 * 86400)
        ticket = self.ticket()
        self.client.post("/auth/verify-otp/", {**ticket, "otp": "000000"})
        output = StringIO()
        call_command("login_report", "--prune", stdout=output)
        self.assertIn("wrong_code  1  1", output.getvalue())
        self.assertNotIn(self.address, output.getvalue())
        self.assertFalse(LoginEvent.objects.filter(pk=old.pk).exists())
        self.assertTrue(LoginEvent.objects.filter(kind="wrong_code").exists())

    def test_ip_limit_ignores_forged_headers(self):
        for i in range(12):
            result = self.client.post(
                self.url,
                {},
                HTTP_X_REAL_IP=f"192.0.2.{i}",
                HTTP_X_FORWARDED_FOR=f"192.0.2.{i}",
            )
            self.assertEqual(result.status_code, 400)
        self.assertEqual(self.client.post("/auth/session/", {}).status_code, 429)
        self.assertTrue(LoginEvent.objects.filter(kind="ip_limit").exists())
        self.assertEqual(
            self.client.post(self.url, {}, REMOTE_ADDR="192.0.2.1").status_code, 400
        )
        with self.settings(OTP_TRUSTED_PROXIES=["127.0.0.1"]):
            self.assertEqual(
                self.client.post(self.url, {}, HTTP_X_REAL_IP="192.0.2.2").status_code,
                400,
            )

    @patch("apps.accounts.services.otp.send_mail", return_value=0)
    def test_failed_delivery_rolls_back(self, send):
        self.assertEqual(
            self.client.post(self.url, {"email": self.address}).status_code, 503
        )
        self.assertFalse(OTPSession.objects.exists())
        self.assertFalse(User.objects.exists())
        with self.settings(EMAIL_HOST=""):
            self.assertEqual(
                self.client.post(self.url, {"email": self.address}).status_code, 503
            )
        send.assert_called_once()

    def test_failed_resend_preserves_previous_ticket(self):
        ticket = self.ticket()
        self.advance(31)
        with patch(
            "apps.accounts.services.otp.send_mail",
            side_effect=TimeoutError("secret details"),
        ):
            with self.assertLogs("phones", level="WARNING") as logs:
                r = self.client.post(self.url, {"email": self.address})
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("secret details", str(logs.output))
        self.assertEqual(self.client.post("/auth/verify-otp/", ticket).status_code, 200)

    def test_check_email_only_sends_on_explicit_flag(self):
        from io import StringIO
        from django.core.management import call_command

        out = StringIO()
        call_command("check_email", stdout=out)
        self.assertEqual(len(mail.outbox), 0)
        call_command("check_email", send_to_self=True, stdout=out)
        self.assertEqual(mail.outbox[0].to, ["app@example.org"])
        self.assertFalse(OTPSession.objects.exists())

    @override_settings(
        EMAIL_HOST_USER="app@example.org",
        EMAIL_HOST_PASSWORD="sensitive",
        EMAIL_USE_TLS=False,
        EMAIL_USE_SSL=False,
    )
    def test_no_credentials_over_plaintext(self):
        from django.core.management import call_command, CommandError

        with self.assertRaisesMessage(CommandError, "Enable STARTTLS"):
            call_command("check_email")
        self.assertEqual(
            self.client.post(self.url, {"email": self.address}).status_code, 503
        )
        self.assertFalse(mail.outbox)

    @patch("apps.accounts.management.commands.check_email.get_connection")
    def test_auth_error_redacted(self, connect):
        from smtplib import SMTPAuthenticationError
        from django.core.management import call_command, CommandError

        connect.side_effect = SMTPAuthenticationError(535, b"secret text")
        with self.assertRaises(CommandError) as caught:
            call_command("check_email")
        self.assertIn("App Password", str(caught.exception))
        self.assertNotIn("secret", str(caught.exception))


@override_settings(
    EMAIL_HOST="smtp.test",
    DEFAULT_FROM_EMAIL="app@example.org",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ConcurrentLoginTests(APITransactionTestCase):
    def test_simultaneous_requests_send_only_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections

        start = Barrier(2, timeout=10)

        def send(ip):
            try:
                start.wait()
                return (
                    APIClient()
                    .post(
                        "/auth/request-otp/",
                        {"email": "concurrent@example.org"},
                        REMOTE_ADDR=ip,
                    )
                    .status_code
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(send, ["192.0.2.1", "192.0.2.2"]))
        self.assertCountEqual(statuses, [200, 429])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(OTPSession.objects.count(), 1)
