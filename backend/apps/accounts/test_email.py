import re
from unittest.mock import patch
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from .models import OTPSession, User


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

    def test_superseded_expired_and_locked(self):
        first = self.ticket()
        self.assertEqual(
            self.client.post(self.url, {"email": self.address}).status_code, 429
        )
        self.assertEqual(len(mail.outbox), 1)
        OTPSession.objects.update(created_at=timezone.now() - timedelta(seconds=31))
        second = self.ticket()
        verify = "/auth/verify-otp/"
        self.assertEqual(self.client.post(verify, first).status_code, 400)
        OTPSession.objects.update(
            created_at=timezone.now() - timedelta(seconds=121),
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.assertEqual(self.client.post(verify, second).status_code, 400)
        third = self.ticket()
        for _ in range(4):
            self.assertEqual(
                self.client.post(verify, {**third, "otp": "000000"}).status_code, 400
            )
        self.assertEqual(self.client.post(verify, third).status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_rate_limit_and_inactive(self):
        User.objects.create_user(email=self.address, is_active=False)
        self.client.post(self.url, {"email": self.address})
        self.assertFalse(mail.outbox)
        User.objects.update(is_active=True)
        for _ in range(4):
            self.ticket()
            OTPSession.objects.update(created_at=timezone.now() - timedelta(seconds=31))
        self.assertEqual(
            self.client.post(self.url, {"email": self.address}).status_code, 429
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
        OTPSession.objects.update(created_at=timezone.now() - timedelta(seconds=31))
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
