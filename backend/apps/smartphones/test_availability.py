from datetime import timedelta
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase
from django.utils import timezone
from requests import Timeout

from . import zoomit
from .models import PriceCheck, PriceHistory, Smartphone
from .services import check_price
from .tasks import refresh_prices, refresh_market, discover_phones
from django.db import OperationalError


class PriceAvailabilityTests(TestCase):
    @patch("apps.smartphones.tasks.call_command")
    def test_scheduled_jobs_retry_temporary_database_failure(self, command):
        command.side_effect = [OperationalError("db unavailable"), None, None, None]
        self.assertTrue(refresh_market.apply().successful())
        self.assertEqual(command.call_count, 4)
        self.assertEqual(
            [c.kwargs["source"] for c in command.call_args_list],
            ["zoomit", "torob", "zoomit", "torob"],
        )
        command.reset_mock()
        command.side_effect = [OperationalError("db unavailable"), None]
        self.assertTrue(discover_phones.apply().successful())
        self.assertEqual(command.call_count, 2)

    @patch(
        "apps.smartphones.tasks.call_command", side_effect=OperationalError("offline")
    )
    def test_market_retry_exhausted(self, command):
        self.assertTrue(refresh_market.apply().failed())
        self.assertEqual(command.call_count, 8)

    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phone = Smartphone.objects.get(name="iPhone 17 Pro")

    def sync(self, apply=True):
        call_command("sync_prices", phone=self.phone.pk, apply=apply)

    def available(self):
        return self.client.get("/api/smartphones/?available_only=1").json()["data"]

    def recommendations(self):
        return self.client.post(
            "/api/recommendations/preview/?available_only=1",
            {},
            content_type="application/json",
        ).json()

    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_preview_and_unchanged_quotes(self, quote):
        self.sync(apply=False)
        self.assertFalse(PriceCheck.objects.exists())
        self.assertEqual(self.available(), [])
        self.sync()
        check = PriceCheck.objects.get()
        price = check.verified_price
        PriceCheck.objects.update(checked_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.available(), [])
        self.assertEqual(self.recommendations()["count"], 0)
        self.sync()
        check.refresh_from_db()
        self.assertEqual(check.verified_price_id, price.pk)
        self.assertEqual(self.phone.price_history.count(), 2)
        self.assertGreater(check.checked_at, price.created_at)
        (item,) = self.available()
        self.assertEqual(item["price_check"]["status"], "available")
        self.assertEqual(item["price_check"]["source"], "zoomit")
        self.assertEqual(item["price_check"]["verified_price_id"], price.pk)
        self.assertEqual(item["latest_price"], 350000000)
        self.assertEqual(self.recommendations()["count"], 1)

    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_unavailable_and_failed_checks_keep_history(self, quote):
        self.sync()
        for error, status in [
            (zoomit.OutOfStock("Out of stock"), "out_of_stock"),
            (zoomit.Unavailable("No match"), "unmatched"),
            (Timeout(), "error"),
        ]:
            with self.subTest(status=status):
                quote.side_effect = error
                if status == "error":
                    with self.assertRaises(CommandError):
                        self.sync()
                else:
                    self.sync()
                self.assertEqual(self.available(), [])
                self.assertEqual(self.recommendations()["count"], 0)
                data = self.client.get(f"/api/smartphones/{self.phone.pk}/").json()[
                    "data"
                ]
                self.assertEqual(data["price_check"]["status"], status)
                self.assertIsNone(data["price_check"]["verified_price_id"])
                self.assertEqual(data["latest_price"], 350000000)
                self.assertEqual(len(data["price_history"]), 2)

    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_manual_price_cannot_inherit_verification(self, quote):
        self.sync()
        PriceHistory.objects.create(smartphone=self.phone, price=1)
        self.assertEqual(self.available(), [])
        self.assertEqual(self.recommendations()["count"], 0)

    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_changing_capacity_invalidates_quote(self, quote):
        self.sync()
        self.phone.refresh_from_db()
        self.assertEqual(self.phone.price_check.status, "available")
        self.phone.storage_gb = 512
        self.phone.save()
        self.assertFalse(PriceCheck.objects.exists())
        self.assertEqual(self.available(), [])

    @patch("apps.smartphones.zoomit.quote")
    def test_catalog_change_during_lookup(self, quote):
        def changed(phone):
            Smartphone.objects.filter(pk=phone.pk).update(ram_gb=8)
            return 50000000

        quote.side_effect = changed
        with self.assertRaisesRegex(ValueError, "Catalog changed"):
            check_price(self.phone, "zoomit", apply=True)
        self.assertFalse(PriceCheck.objects.exists())
        self.assertEqual(self.phone.price_history.count(), 1)

    @patch("apps.smartphones.management.commands.sync_prices.sync_lock")
    @patch("apps.smartphones.zoomit.quote")
    def test_busy_worker_skips_calls(self, quote, lock):
        lock.return_value.__enter__.return_value = False
        with self.assertRaisesRegex(CommandError, "Another price sync"):
            refresh_prices.run()
        quote.assert_not_called()

    @patch("apps.smartphones.management.commands.sync_prices.sleep")
    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_periodic_task_updates_full_catalog(self, quote, sleep):
        refresh_prices.run()
        self.assertEqual(quote.call_count, 5)
        self.assertEqual(PriceCheck.objects.filter(status="available").count(), 5)
        with self.assertNumQueries(1):
            self.assertEqual(len(self.available()), 5)

    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_brand_rename_invalidates_but_resave_keeps_check(self, quote):
        self.sync()
        brand = self.phone.brand
        brand.save()
        self.assertEqual(len(self.available()), 1)
        brand.name = "New Brand"
        brand.save()
        self.assertEqual(self.available(), [])

    @patch("apps.smartphones.zoomit.quote", return_value=350000000)
    def test_editing_a_quote_clears_verification(self, quote):
        self.sync()
        price = PriceCheck.objects.get().verified_price
        price.price = 1
        price.save()
        self.assertEqual(self.available(), [])

    @patch("apps.smartphones.zoomit.requests.get")
    def test_no_offer_with_explicit_unavailable_marker(self, get):
        import json

        url = zoomit.url(self.phone)
        data = {"@type": "Product", "url": url, "alternateName": "Apple iPhone 17 Pro"}
        payload = '{"product":{"slug":"apple-iphone-17-pro","inStock":false}}'
        get.return_value.status_code = 200
        get.return_value.content = f'<script type="application/ld+json">{json.dumps(data)}</script><script>self.__next_f.push({json.dumps([1,payload])})</script>'.encode()
        self.sync()
        self.assertEqual(PriceCheck.objects.get().status, "out_of_stock")


class ComparisonPriceTests(TestCase):
    def test_comparison_only_shows_verified_primary_price(self):
        from .services import record_check

        call_command("create_smartphone_data")
        first, second = Smartphone.objects.order_by("pk")[:2]
        record_check(
            first,
            "zoomit",
            "available",
            amount=120000000,
            url="https://www.zoomit.ir/product/apple-iphone-17-pro/",
            variants={(12, 1024): 110000000},
        )

        def prices():
            rows = self.client.get(
                "/api/smartphones/compare/", {"ids": f"{first.pk},{second.pk}"}
            ).json()["data"]
            return [row["verified_primary_price"] for row in rows]

        self.assertEqual(prices(), [120000000, None])
        PriceCheck.objects.update(checked_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(prices(), [None, None])
