import json
from datetime import timedelta
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase
from django.utils import timezone

from .merchants import extract_offers
from .models import (
    DiscoveryRun,
    PriceAlert,
    PricePoint,
    PriceNotification,
    PriceRejection,
    VariantOffer,
    Smartphone,
)
from .services import check_price
from .tasks import discover_phones
from .test_import import markup, sample
from .zoomit import Quotes
from apps.accounts.models import User


def offer(amount=65_000_000, **fields):
    return {
        "store": {"slug": "technolife"},
        "available": True,
        "kind": "Online",
        "price": {"currency": "IRT", "amount": amount},
        "attributes": {
            "condition": "New",
            "tags": [{"key": "storage", "value": "128"}, {"key": "ram", "value": "8"}],
        },
        "description": "ظرفیت ۱۲۸ گیگابایت رم ۸ گیگابایت",
        "click": {
            "url": "https://www.technolife.com/product-1/phone",
            "outOfStock": False,
        },
        "checkedAt": timezone.now().isoformat(),
        **fields,
    }


def product():
    slug = "demo-x"
    html = sample()
    # Replace the JSON-LD head and provide two alternatives for the same storage.
    product_data = {
        "@type": "Product",
        "url": "https://www.zoomit.ir/product/demo-x/",
        "alternateName": "Demo X",
        "brand": {"alternateName": "Demo"},
        "image": [
            "https://api2.zoomit.ir/media/real-product-id",
            "https://invalid.test/a",
        ],
        "offers": {
            "availability": "https://schema.org/InStock",
            "priceCurrency": "IRR",
            "lowPrice": 650000000,
        },
    }
    raw = json.loads(html.split("self.__next_f.push(")[1].split(")</script>")[0])
    specs = json.loads(raw[1])
    next(x for x in specs if x["id"] == 12458)[
        "value"
    ] += "\n128 گیگابایت / 6 گیگابایت رم"
    specs.append({"id": 12433, "title": "OS", "value": "Android 16"})
    body = {
        "fields": specs,
        "product": {
            "slug": slug,
            "inStock": True,
            "scopes": [{"now": 65000000}, {"value": "black", "now": 65000000}],
        },
        "initial": {"slug": slug, "online": [offer()]},
    }
    return (
        markup(product_data)
        + "<script>self.__next_f.push("
        + json.dumps([1, json.dumps(body, separators=(",", ":"))])
        + ")</script>"
    )


class MerchantTests(TestCase):
    @patch("apps.smartphones.management.commands.import_smartphones.sleep")
    @patch("apps.smartphones.management.commands.import_smartphones.fetch")
    def test_scheduled_rail_import_visible_in_api_and_staff_report(self, fetch, sleep):
        shelf = (
            '<div aria-label="جدیدترین محصولات"><a href="/product/demo-x/">X</a></div>'
        )
        popular = markup(
            {
                "@type": "ItemList",
                "itemListElement": [{"url": "https://www.zoomit.ir/product/demo-x/"}],
            }
        )
        fetch.side_effect = [shelf, product(), popular, shelf, popular]
        for _ in range(2):
            discover_phones.apply(throw=True)
        first, repeat = DiscoveryRun.objects.order_by("pk")
        self.assertEqual(
            (first.status, first.examined, first.added_names, first.priced),
            ("success", 1, ["Demo X"], 1),
        )
        self.assertEqual(
            (repeat.examined, repeat.added_names, repeat.priced), (0, [], 0)
        )
        phone = Smartphone.objects.get()
        self.assertEqual(phone.variants.count(), 2)
        self.assertEqual(PricePoint.objects.count(), 1)
        (item,) = self.client.get("/api/smartphones/?available_only=1").json()["data"]
        self.assertEqual(item["latest_price"], 65000000)
        self.assertEqual(item["id"], phone.pk)
        self.assertEqual(item["image_url"], phone.details["photos"][0])
        staff = User.objects.create_user("09111111111", is_staff=True)
        self.client.force_login(staff)
        report = self.client.get("/admin/market/")
        self.assertContains(report, "کشف گوشی‌های جدید")
        self.assertContains(report, "Demo X")

    def test_exact_ram_and_storage(self):
        opts = {128: {6, 8}}
        rows = [offer(), offer(66_000_000)]
        result = extract_offers(rows, opts)
        self.assertEqual(list(result), [(8, 128, "z_technolife")])
        self.assertEqual(next(iter(result.values()))[0], 65_000_000)
        free_text = offer(attributes={"condition": "New", "tags": []})
        self.assertTrue(extract_offers([free_text], opts))
        self.assertFalse(
            extract_offers([dict(free_text, description="حافظه ۱۲۸")], opts)
        )
        self.assertFalse(extract_offers(rows, {128: {6}}))

    def test_reject_unsafe_stale_and_incompatible_rows(self):
        for row in [
            offer(description="ظرفیت 256 گیگابایت رم 8"),
            offer(description="ظرفیت 128 رم 6"),
            offer(description="بدون رجیستر"),
            offer(description="کارکرده"),
            offer(checkedAt=(timezone.now() - timedelta(days=2)).isoformat()),
            offer(checkedAt="bad"),
            offer(available=False),
            offer(
                click={
                    "url": "https://technolife.com.invalid.test/x",
                    "outOfStock": False,
                }
            ),
            offer(price={"amount": 65000000, "currency": "IRR"}),
            offer(attributes={"condition": "Used", "tags": []}),
            offer(
                attributes={
                    "condition": "New",
                    "tags": [{"key": "registration", "value": "unregistered"}],
                }
            ),
            {},
            None,
        ]:
            with self.subTest(row=row):
                self.assertFalse(extract_offers([row], {128: {6, 8}}))

    @patch("apps.smartphones.management.commands.import_smartphones.sleep")
    @patch("apps.smartphones.management.commands.import_smartphones.fetch")
    def test_discovery_imports_verified_offer_and_photos_in_one_fetch(
        self, fetch, sleep
    ):
        listing = markup(
            {
                "@type": "ItemList",
                "itemListElement": [{"url": "https://www.zoomit.ir/product/demo-x/"}],
            }
        )
        fetch.side_effect = [listing, product(), listing, product(), listing]
        call_command("import_smartphones", live=True)
        self.assertFalse(Smartphone.objects.exists())
        for _ in range(2):
            call_command("import_smartphones", live=True, apply=True)
        self.assertEqual(fetch.call_count, 5)
        p = Smartphone.objects.get()
        self.assertEqual(p.variants.count(), 2)
        self.assertEqual(p.ram_gb, 6)
        self.assertFalse(p.price_history.exists())
        self.assertEqual(p.details["os"], "Android 16")
        self.assertEqual(
            p.details["photos"], ["https://api2.zoomit.ir/media/real-product-id"]
        )
        (item,) = self.client.get("/api/smartphones/?available_only=1").json()["data"]
        self.assertEqual(item["ram_gb"], 8)
        self.assertEqual(item["latest_price"], 65000000)
        self.assertEqual(item["price_check"]["source"], "z_technolife")
        self.assertEqual(item["image_url"], p.details["photos"][0])
        self.assertEqual(PricePoint.objects.count(), 1)


class OutlierTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phone = Smartphone.objects.get(name="iPhone 17 Pro")
        cls.variant = cls.phone.variants.get()

    def apply(self, quote, apply=True):
        with patch("apps.smartphones.zoomit.quote", return_value=quote):
            check_price(self.phone, "zoomit", apply=apply)

    def test_quarantine_does_not_notify_or_replace_history(self):
        self.apply(100_000_000)
        PriceAlert.objects.create(
            user=User.objects.create_user("09121111111"),
            variant=self.variant,
            target_price=80_000_000,
        )
        self.apply(10_000_000, False)
        self.assertFalse(PriceRejection.objects.exists())
        self.apply(10_000_000)
        self.assertEqual(PriceRejection.objects.get().reference, 100_000_000)
        self.assertEqual(PricePoint.objects.get().price, 100_000_000)
        self.assertFalse(PriceNotification.objects.exists())
        self.assertEqual(
            self.client.get("/api/smartphones/?available_only=1").json()["data"], []
        )
        self.apply(79_000_000)
        self.assertEqual(PriceNotification.objects.get().price, 79_000_000)

    def test_seller_outlier_and_bounds(self):
        sellers = {
            (12, 256, source): (
                price,
                "https://www.zoomit.ir/product/apple-iphone-17-pro/",
                timezone.now(),
            )
            for source, price in [
                ("z_technolife", 100_000_000),
                ("z_digikala", 105_000_000),
                ("z_mobit", 10_000_000),
            ]
        }
        self.apply(
            Quotes(
                {(12, 256): 10_000_000, (12, 512): 2000}, sellers, "alternate_offers"
            )
        )
        self.assertEqual(PriceRejection.objects.count(), 3)
        self.assertEqual(VariantOffer.objects.count(), 2)
        self.assertEqual(PricePoint.objects.count(), 2)
        other = Smartphone.objects.exclude(pk=self.phone.pk).first()
        compared = self.client.get(
            "/api/smartphones/compare/", {"ids": f"{self.phone.pk},{other.pk}"}
        ).json()["data"]
        self.assertEqual(compared[0]["verified_primary_price"], 100_000_000)
        self.apply({(12, 256): None})
        self.assertFalse(VariantOffer.objects.exists())

    @patch("apps.smartphones.listings.sleep")
    @patch("apps.smartphones.listings.fetch_page")
    def test_listing_page_failure_preserves_previous_offers(self, fetch, sleep):
        entry = (
            ("apple-iphone-17-pro", 12, 256),
            (110_000_000, "https://torob.com/p/test/"),
        )
        fetch.side_effect = [[entry], [entry], ValueError("Invalid page")]
        call_command("sync_prices", source="torob", apply=True)
        with self.assertRaises(CommandError):
            call_command("sync_prices", source="torob", pages=2, apply=True)
        self.assertEqual(VariantOffer.objects.get().price, 110_000_000)
