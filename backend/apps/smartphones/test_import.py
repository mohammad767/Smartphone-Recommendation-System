import json
import os
from datetime import timedelta
from io import StringIO
from unittest.mock import Mock, call, patch

from celery.schedules import schedule
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from config.celery import initial_sync, market_schedule
from .management.commands.import_smartphones import discover, SNAPSHOT
from .models import DiscoveryRun, Smartphone, PriceHistory
from .specs import BASE, capacity, extract
from .tasks import discover_phones
from .zoomit import url


def markup(data):
    return '<script type="application/ld+json">' + json.dumps(data) + "</script>"


def sample(status="عرضه شده"):
    product = {
        "@type": "Product",
        "url": BASE + "demo-x/",
        "alternateName": "Demo X",
        "brand": {"alternateName": "Demo"},
    }
    fields = {
        12428: status,
        12442: "IPS LCD",
        12443: "90 هرتز",
        12445: "~422 پیکسل در اینچ",
        12452: "Sample Chip",
        12458: "128 گیگابایت / 8 گیگابایت رم",
        12466: "50 مگاپیکسل",
        12488: "4500 میلی‌آمپر ساعت",
    }
    payload = json.dumps(
        [{"id": k, "title": "field", "value": v} for k, v in fields.items()],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        markup(product)
        + "<script>self.__next_f.push("
        + json.dumps([1, payload])
        + ")</script>"
    )


class ScheduleTests(SimpleTestCase):
    @patch.dict(os.environ, AUTO_IMPORT_PHONES="1")
    def test_startup_order_and_daily_interval(self):
        sender = Mock()
        initial_sync(sender)
        self.assertEqual(
            sender.app.send_task.call_args_list,
            [
                call(discover_phones.name, expires=3600),
                call("apps.smartphones.tasks.refresh_market", expires=900),
            ],
        )
        entry = market_schedule()["discover-phones"]
        self.assertEqual(entry["task"], discover_phones.name)
        now = timezone.now()
        daily = schedule(entry["schedule"], nowfun=lambda: now)
        self.assertFalse(daily.is_due(now - timedelta(hours=23, minutes=59)).is_due)
        self.assertTrue(daily.is_due(now - timedelta(days=1)).is_due)

    @patch.dict(os.environ, AUTO_IMPORT_PHONES="0")
    def test_disabled_discovery_leaves_price_refresh_enabled(self):
        sender = Mock()
        initial_sync(sender)
        sender.app.send_task.assert_called_once_with(
            "apps.smartphones.tasks.refresh_market", expires=900
        )
        self.assertNotIn("discover-phones", market_schedule())


class CatalogImportTests(TestCase):
    @patch("apps.smartphones.management.commands.import_smartphones.requests.get")
    def test_transient_failure_retries_then_succeeds(self, get):
        known = markup(
            {
                "@type": "ItemList",
                "itemListElement": [{"url": BASE + "apple-iphone-17-pro/"}],
            }
        )
        call_command("create_smartphone_data")
        good = Mock(status_code=200, content=known.encode())
        get.side_effect = [Mock(status_code=503), good, good]
        result = discover_phones.apply()
        self.assertTrue(result.successful(), str(result.result))
        self.assertEqual(
            list(DiscoveryRun.objects.order_by("pk").values_list("status", flat=True)),
            ["failed", "success"],
        )

    def test_snapshot_repeatable_and_no_fabricated_prices(self):
        rows = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        self.assertGreater(len(rows), 100)
        call_command("import_smartphones", stdout=StringIO())
        self.assertEqual(Smartphone.objects.count(), 0)
        for _ in range(2):
            call_command("import_smartphones", apply=True, stdout=StringIO())
            self.assertEqual(Smartphone.objects.count(), len(rows))
        from .models import PhoneVariant

        variants = json.loads(
            SNAPSHOT.with_name("variants.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(variants), len(rows))
        self.assertGreater(PhoneVariant.objects.count(), 503)
        self.assertEqual(PhoneVariant.objects.count(), sum(map(len, variants.values())))
        self.assertTrue(all(p.details.get("photos") for p in Smartphone.objects.all()))
        self.assertFalse(PriceHistory.objects.exists())
        self.assertFalse(
            Smartphone.objects.filter(chipset__antutu_score__isnull=False).exists()
        )
        self.assertFalse(Smartphone.objects.filter(performance_score__lte=0).exists())

    def test_capacity_pair(self):
        self.assertEqual(
            capacity(
                "128 گیگابایت / 4 گیگابایت رم\n128 گیگابایت / 8 گیگابایت رم\n256 گیگابایت / 12 گیگابایت رم"
            ),
            (256, 12),
        )
        with self.assertRaises(ValueError):
            capacity("128 GB")

    def test_reject_unreleased_or_wrong_page(self):
        with self.assertRaises(ValueError):
            extract("demo-x", sample("معرفی نشده"))
        with self.assertRaises(ValueError):
            extract("wrong", sample())

    @patch("apps.smartphones.management.commands.import_smartphones.sleep")
    @patch("apps.smartphones.management.commands.import_smartphones.fetch")
    def test_automatic_discovery_and_existing_phone_preserved(self, fetch, sleep):
        listing = markup(
            {
                "@type": "ItemList",
                "itemListElement": [
                    {"url": "https://example.org/product/unknown/"},
                    {"url": BASE + "demo-x/"},
                ],
            }
        )
        self.assertEqual(list(discover(listing)), ["demo-x"])
        fetch.side_effect = [listing, sample(), listing, listing, listing]
        discover_phones.run()
        phone = Smartphone.objects.get()
        self.assertIsNone(phone.fast_charging_w)
        self.assertEqual(phone.display_ppi, 422)
        self.assertEqual(url(phone), BASE + "demo-x/")
        phone.battery_mah = 5001
        phone.save()
        discover_phones.run()
        phone.refresh_from_db()
        self.assertEqual(phone.battery_mah, 5001)
        self.assertEqual(
            fetch.call_args_list,
            [
                call("list/mobile/?sort=Newest"),
                call("demo-x/"),
                call("list/mobile/"),
                call("list/mobile/?sort=Newest"),
                call("list/mobile/"),
            ],
        )
        self.assertEqual(
            list(
                DiscoveryRun.objects.order_by("pk").values_list(
                    "examined", "added_names", "priced"
                )
            ),
            [(1, ["Demo X"], 0), (0, [], 0)],
        )

    @patch("apps.smartphones.management.commands.import_smartphones.sleep")
    @patch("apps.smartphones.management.commands.import_smartphones.fetch")
    def test_partial_run_is_reported_and_resumes_without_duplicates(self, fetch, sleep):
        listing = markup(
            {"@type": "ItemList", "itemListElement": [{"url": BASE + "demo-x/"}]}
        )
        fetch.side_effect = [
            listing,
            sample(),
            CommandError("HTTP 503"),
            listing,
            listing,
        ]
        with self.assertRaisesMessage(CommandError, "HTTP 503"):
            discover_phones.run()
        run = DiscoveryRun.objects.get()
        self.assertEqual(run.status, "failed")
        self.assertIsNotNone(run.finished_at)
        self.assertEqual(run.added_names, ["Demo X"])
        discover_phones.run()
        self.assertEqual(Smartphone.objects.count(), 1)
        self.assertEqual(DiscoveryRun.objects.latest("pk").status, "success")

    @patch("apps.smartphones.management.commands.import_smartphones.sleep")
    @patch("apps.smartphones.management.commands.import_smartphones.fetch")
    def test_newest_preview_ignores_external_links_and_unreleased_phones(
        self, fetch, sleep
    ):
        rail = """
          <div aria-label="جدیدترین محصولات">
            <a href="https://other.invalid/product/fake/">Fake</a>
            <a href="/product/bad/path/">Bad path</a>
            <a href="/product/demo-x/">Demo X</a>
          </div>"""
        fetch.side_effect = [rail, sample("معرفی نشده"), rail]
        output = StringIO()
        call_command(
            "import_smartphones", live=True, include_newest=True, stdout=output
        )
        self.assertEqual(
            fetch.call_args_list,
            [call("list/mobile/?sort=Newest"), call("demo-x/"), call("list/mobile/")],
        )
        self.assertIn("Preview: 0", output.getvalue())
        self.assertFalse(DiscoveryRun.objects.exists())
        self.assertFalse(Smartphone.objects.exists())

    def test_comparison(self):
        call_command("create_smartphone_data", stdout=StringIO())
        a, b = Smartphone.objects.order_by("pk").values_list("pk", flat=True)[:2]
        path = "/api/smartphones/compare/"
        result = self.client.get(path, {"ids": f"{b},{a}"}).json()["data"]
        self.assertEqual([x["id"] for x in result], [b, a])
        self.assertGreater(result[0]["battery_score"], 0)
        for ids in (str(a), f"{a},{a}", "1,abc", "1,2,3,4,5"):
            self.assertEqual(self.client.get(path, {"ids": ids}).status_code, 400)
        self.assertEqual(self.client.get(path, {"ids": f"{a},999999"}).status_code, 404)

    def test_docs(self):
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)
        schema = self.client.get("/api/schema/?format=json").json()
        self.assertIn("/api/smartphones/compare/", schema["paths"])
        self.assertIn("/auth/verify-otp/", schema["paths"])
