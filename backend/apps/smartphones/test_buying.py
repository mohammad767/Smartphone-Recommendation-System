from datetime import timedelta
from smtplib import SMTPDataError
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from .alert_email import claim
from .models import Smartphone, PriceCheck, PriceNotification, PricePoint, VariantOffer
from .services import record_check
from .tasks import deliver_price_emails


@override_settings(
    EMAIL_HOST="smtp.test",
    DEFAULT_FROM_EMAIL="app@example.org",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class BuyingTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.a = User.objects.create_user(email="buyer@example.org")
        cls.phones = list(Smartphone.objects.order_by("pk"))
        cls.p = cls.phones[0]
        cls.v = cls.p.variants.get()
        cls.other = cls.p.variants.create(ram_gb=16, storage_gb=1024)
        cls.url = f"/api/alerts/{cls.v.pk}/"

    def price(self, value=60000000, phone=None, variants=None):
        record_check(
            phone or self.p,
            "zoomit",
            "available",
            amount=value,
            url="https://www.zoomit.ir/product/x/",
            variants=variants,
        )

    def watch(self, enabled=True, target=60000000):
        return self.client.put(
            self.url, {"target_price": target, "email_enabled": enabled}, format="json"
        )

    def test_exact_alert_queued_once_to_login_only(self):
        self.assertEqual(self.watch().status_code, 401)
        self.client.force_authenticate(self.a)
        self.assertTrue(self.watch().json()["data"]["email_enabled"])
        self.price(70000000, variants={(16, 1024): 50000000})
        self.assertFalse(PriceNotification.objects.exists())
        self.price()
        self.price()
        self.assertEqual(PriceNotification.objects.get().email_status, "pending")
        self.assertFalse(mail.outbox)
        self.assertEqual(deliver_price_emails.run(), 1)
        self.assertEqual(deliver_price_emails.run(), 0)
        self.assertEqual(mail.outbox[0].to, [self.a.email])
        self.assertIn(self.p.name, mail.outbox[0].body)
        self.assertIn("60,000,000", mail.outbox[0].body)
        notification = self.client.get("/api/alerts/").json()["data"][0]["notification"]
        self.assertEqual(notification["email_status"], "sent")
        self.assertTrue(notification["email_sent_at"])

    def test_disabled_unverified_and_cancelled(self):
        phone_user = User.objects.create_user(
            phone="09122222222", email="other@example.org"
        )
        self.client.force_authenticate(phone_user)
        self.assertEqual(self.watch().status_code, 400)
        self.client.force_authenticate(self.a)
        with override_settings(EMAIL_HOST=""):
            self.assertEqual(self.watch().status_code, 503)
        self.watch(False)
        self.price()
        self.assertEqual(PriceNotification.objects.get().email_status, "off")
        self.watch(True, 65000000)
        self.price()
        self.watch(False, 65000000)
        self.assertEqual(PriceNotification.objects.get().email_status, "cancelled")
        self.assertEqual(deliver_price_emails.run(), 0)
        self.assertFalse(mail.outbox)

    @patch(
        "apps.smartphones.alert_email.send_mail",
        side_effect=SMTPDataError(451, b"later"),
    )
    def test_retry_explicit_refusal_only(self, send):
        self.client.force_authenticate(self.a)
        self.watch()
        self.price()
        for attempt in range(3):
            PriceNotification.objects.update(next_attempt=timezone.now())
            deliver_price_emails.run()
            deliver_price_emails.run()
            self.assertEqual(send.call_count, attempt + 1)
        self.assertEqual(PriceNotification.objects.get().email_status, "failed")
        self.watch(True, 70000000)
        self.price()
        send.side_effect = TimeoutError()
        deliver_price_emails.run()
        deliver_price_emails.run()
        self.assertEqual(send.call_count, 4)
        self.assertEqual(PriceNotification.objects.get().email_status, "uncertain")

    def test_stalled_claim_and_expired_alert_never_resend(self):
        self.client.force_authenticate(self.a)
        self.watch()
        self.price()
        self.assertIsNotNone(claim())
        self.assertIsNone(claim())
        PriceNotification.objects.update(
            next_attempt=timezone.now() - timedelta(minutes=1)
        )
        deliver_price_emails.run()
        self.assertEqual(PriceNotification.objects.get().email_status, "uncertain")
        self.watch(True, 70000000)
        self.price()
        PriceNotification.objects.update(sent_at=timezone.now() - timedelta(hours=25))
        deliver_price_emails.run()
        self.assertFalse(mail.outbox)
        self.assertEqual(PriceNotification.objects.get().email_status, "cancelled")

    def test_advice_is_variant_source_and_day_specific(self):
        url = f"/api/variants/{self.v.pk}/advice/"

        def get():
            return self.client.get(url).json()["data"]

        self.assertEqual(get()["status"], "unavailable")
        self.price(90000000, variants={(16, 1024): 75000000})
        self.assertEqual(get()["status"], "insufficient")
        now = timezone.now()
        for day, value in [(31, 1), (3, 120), (3, 100), (2, 110), (1, 105)]:
            PricePoint.objects.create(
                variant=self.v,
                price=value * 1000000,
                observed_at=now - timedelta(days=day),
                source="zoomit",
            )
            PricePoint.objects.create(
                variant=self.v,
                price=10,
                observed_at=now - timedelta(days=day),
                source="torob",
            )
        result = get()
        self.assertEqual(
            (result["status"], result["days"], result["median"], result["change_pct"]),
            ("low", 3, 105000000, -14.3),
        )
        self.assertEqual(result["current"], 90000000)
        self.price(105000000)
        self.assertEqual(get()["status"], "typical")
        self.price(120000000)
        self.assertEqual(get()["status"], "high")
        PriceCheck.objects.update(checked_at=now - timedelta(hours=25))
        self.assertIsNone(get()["current"])
        self.assertEqual(
            self.client.get(url.replace(f"/{self.v.pk}/", "/999999/")).status_code, 404
        )

    def test_bands_exclude_stale_quotes_and_choose_exact_ram(self):
        url = "/api/smartphones/budget-picks/"
        self.assertTrue(
            all(not r["phone"] for r in self.client.get(url).json()["data"])
        )
        self.price(120000000, variants={(16, 1024): 60000000})
        self.price(200000000, self.phones[1])
        self.price(200000001, self.phones[2])
        rows = self.client.get(url).json()["data"]
        self.assertEqual(
            [x["phone"]["latest_price"] for x in rows],
            [60000000, 120000000, 200000000, 200000001],
        )
        self.assertEqual(rows[0]["phone"]["ram_gb"], 16)
        self.assertEqual(rows[0]["phone"]["storage_gb"], 1024)
        VariantOffer.objects.update(checked_at=timezone.now() - timedelta(days=2))
        self.assertIsNone(self.client.get(url).json()["data"][0]["phone"])
        similar = f"/api/smartphones/{self.phones[4].pk}/similar/?max_price=120000000"
        self.assertEqual(
            [x["id"] for x in self.client.get(similar).json()["data"]], [self.p.pk]
        )
