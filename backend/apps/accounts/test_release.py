from unittest.mock import patch

from django.core.cache import cache
from django.db import OperationalError
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import User


class ServiceTests(APITestCase):
    def test_health(self):
        for url in ("/health/live/", "/health/ready/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response["Cache-Control"])

    def test_database_outage_does_not_break_liveness(self):
        with patch(
            "config.observability.connection.cursor",
            side_effect=OperationalError("private"),
        ):
            self.assertEqual(self.client.get("/health/live/").status_code, 200)
            result = self.client.get("/health/ready/")
            self.assertEqual(result.status_code, 503)
            self.assertEqual(result.json(), {"status": "unavailable"})

    @override_settings(DEBUG=False)
    @patch(
        "apps.smartphones.views.public_catalog",
        side_effect=RuntimeError("private backend details"),
    )
    def test_internal_error_is_traceable_without_input(self, build):
        with self.assertLogs("phones", level="ERROR") as logs:
            response = self.client.get(
                "/api/smartphones/?q=private-query", HTTP_X_REQUEST_ID="private-id"
            )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal server error."})
        self.assertIn(response["X-Request-ID"], logs.output[0])
        self.assertIn("RuntimeError", logs.output[0])
        self.assertNotIn("private", logs.output[0])

    @override_settings(DEBUG=False)
    def test_missing_api_route(self):
        response = self.client.get("/api/unknown/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("detail", response.json())
        self.assertIn("no-store", response["Cache-Control"])

    def test_throttle_scopes(self):
        cache.delete("throttle_refresh_127.0.0.1")
        self.addCleanup(cache.delete, "throttle_refresh_127.0.0.1")
        for _ in range(30):
            self.assertEqual(
                self.client.post("/auth/token/refresh/", {}).status_code, 400
            )
        r = self.client.post("/auth/token/refresh/", {})
        self.assertEqual(r.status_code, 429)
        self.assertIn("Retry-After", r)

    @override_settings(OTP_SENDER="test.sender")
    @patch("apps.accounts.services.otp.import_string")
    def test_inactive_account_never_sends_otp(self, sender):
        user = User.objects.create_user("09111111111", is_active=False)
        self.addCleanup(cache.delete, "throttle_anon_127.0.0.1")
        r = self.client.post("/auth/request-otp/", {"phone": user.phone})
        self.assertEqual(r.status_code, 503)
        self.assertIn("no-store", r["Cache-Control"])
        sender.assert_not_called()
