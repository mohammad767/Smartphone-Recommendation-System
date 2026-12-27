from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User, LoginEvent
from apps.smartphones.models import Smartphone, PriceHistory
from apps.users.models import UserPreference
from apps.recommendation.scoring import performance_score


class RecommendationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phone = Smartphone.objects.get(name="OnePlus 13")
        cls.user = User.objects.create_user("09123456789")

    def test_seed_is_repeatable(self):
        call_command("create_smartphone_data")
        self.assertEqual(PriceHistory.objects.count(), 5)
        self.assertGreater(self.phone.performance_score, 0)
        self.phone.full_clean()

    def test_latest_price_and_inclusive_budget(self):
        preview = "/api/recommendations/preview/"
        budget = {"min_price": 65000000, "max_price": 65000000}
        result = self.client.post(preview, budget, format="json").json()
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["results"][0]["smartphone"]["id"], self.phone.pk)
        PriceHistory.objects.create(smartphone=self.phone, price=80000000)
        self.assertEqual(
            self.client.post(preview, budget, format="json").json()["count"], 0
        )
        self.assertFalse(UserPreference.objects.exists())

    def test_persisted_preferences_and_brand_bonus(self):
        url = "/user/preferences/"
        self.client.force_authenticate(self.user)
        data = {"preferred_brand": self.phone.brand_id, "max_price": 65000000}
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.assertEqual(self.client.post(url, data).status_code, 409)
        result = self.client.get("/api/recommendations/").json()["results"][0]
        self.assertEqual(
            result["recommendation_score"],
            round(sum(result["breakdown"].values()) / 4 + 10, 2),
        )
        self.assertEqual(
            self.client.patch(url, {"min_price": 70000000}).status_code, 400
        )
        self.assertEqual(
            self.client.patch(url, {"max_price": None}, format="json").status_code, 200
        )
        self.assertEqual(
            self.client.get("/api/recommendations/?page_size=2").json()["count"], 5
        )

    def test_zero_weights_rejected(self):
        weights = {
            key + "_weight": 0
            for key in ("camera", "display", "battery", "performance")
        }
        self.assertEqual(
            self.client.post("/api/recommendations/preview/", weights).status_code, 400
        )

    def test_catalog_permissions_and_chipset_update(self):
        self.assertEqual(self.client.get("/api/brands/").status_code, 200)
        self.assertEqual(
            self.client.post("/api/brands/", {"name": "Test"}).status_code, 401
        )
        self.client.force_authenticate(self.user)
        self.assertEqual(
            self.client.patch("/api/recommendations/calc-score/").status_code, 403
        )
        self.user.is_staff = True
        self.assertEqual(
            self.client.patch("/api/recommendations/calc-score/").status_code, 200
        )
        self.assertEqual(
            self.client.delete(f"/api/brands/{self.phone.brand_id}/").status_code, 409
        )
        previous = self.phone.performance_score
        chip = self.phone.chipset
        chip.cpu_frequency_ghz = 2.5
        chip.save()
        self.phone.refresh_from_db()
        # A supplied frequency now contributes only when observed.
        self.assertNotEqual(self.phone.performance_score, previous)
        self.assertEqual(self.phone.performance_score, performance_score(self.phone))


@override_settings(OTP_SENDER="test.sender")
class LoginTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.delete("throttle_anon_127.0.0.1")

    @patch("apps.accounts.services.otp.import_string")
    def test_login_profile_preferences_and_refresh(self, load_sender):
        response = self.client.post("/auth/request-otp/", {"phone": "+989123456789"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("otp", response.data)
        phone, code = load_sender.return_value.call_args.args
        self.assertEqual(phone, "09123456789")
        payload = {"temp_token": str(response.data["temp_token"]), "otp": code}
        tokens = self.client.post("/auth/verify-otp/", payload).json()
        self.assertEqual(
            self.client.post("/auth/verify-otp/", payload).status_code, 400
        )
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
        self.assertEqual(
            self.client.patch("/auth/profile/", {"full_name": "Test"}).json()["data"][
                "full_name"
            ],
            "Test",
        )
        self.assertEqual(
            self.client.post("/user/preferences/", {"camera_weight": 80}).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/recommendations/").status_code, 200)
        refresh = {"refresh": tokens["refresh"]}
        self.assertEqual(
            self.client.post("/auth/token/refresh/", refresh).status_code, 200
        )
        self.assertEqual(
            self.client.post("/auth/token/refresh/", refresh).status_code, 401
        )

    @override_settings(OTP_SENDER=None)
    def test_no_sender(self):
        self.assertEqual(
            self.client.post(
                "/auth/request-otp/", {"phone": "09123456789"}
            ).status_code,
            503,
        )
        self.assertFalse(User.objects.exists())

    @override_settings(
        OTP_SENDER="apps.accounts.services.otp.send_webhook",
        OTP_WEBHOOK_URL="https://example.invalid/sms",
        OTP_WEBHOOK_TOKEN="test",
    )
    @patch("requests.post")
    def test_gateway_failure_rolls_back_session(self, send):
        send.return_value.status_code = 502
        response = self.client.post("/auth/request-otp/", {"phone": "09123456789"})
        self.assertEqual(response.status_code, 503)
        self.assertFalse(User.objects.get().otp_sessions.exists())
        self.assertFalse(send.call_args.kwargs["allow_redirects"])

    @patch("apps.accounts.services.otp.import_string")
    def test_superseded_and_locked_codes(self, load_sender):
        def request_code():
            response = self.client.post("/auth/request-otp/", {"phone": "09123456789"})
            return {
                "temp_token": str(response.data["temp_token"]),
                "otp": load_sender.return_value.call_args.args[1],
            }

        from datetime import timedelta
        from django.utils import timezone

        old = request_code()
        self.assertEqual(
            self.client.post(
                "/auth/request-otp/", {"phone": "+989123456789"}
            ).status_code,
            429,
        )
        LoginEvent.objects.update(created_at=timezone.now() - timedelta(seconds=31))
        current = request_code()
        url = "/auth/verify-otp/"
        self.assertEqual(self.client.post(url, old).status_code, 400)
        for attempt in range(4):
            payload = dict(current, otp="000000")
            if attempt >= 2:
                with patch(
                    "apps.accounts.services.login_guard.picture", return_value="image"
                ) as picture:
                    result = self.client.post(url, payload)
                self.assertEqual(result.status_code, 403)
                payload.update(
                    captcha_id=result.data["captcha_id"],
                    captcha_answer=picture.call_args.args[0],
                )
            self.assertEqual(
                self.client.post(url, payload).status_code, 429 if attempt == 3 else 400
            )
        self.assertEqual(self.client.post(url, current).status_code, 429)
