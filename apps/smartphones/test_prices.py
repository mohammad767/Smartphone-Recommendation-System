from unittest.mock import patch
from django.core.management import call_command, CommandError
from django.test import TestCase
from apps.smartphones.models import Smartphone
from apps.smartphones.digikala import matches


class PriceSyncTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phone = Smartphone.objects.get(name="Galaxy S25 Ultra")
        cls.phone.digikala_id = 123
        cls.phone.save()

    def setUp(self):
        self.product = {
            "id": 123,
            "title_en": "Samsung Galaxy S25 Ultra Dual SIM 256GB And 12GB RAM Mobile Phone",
            "status": "marketable",
            "default_variant": {"price": {"selling_price": 890000000}},
        }

    @patch("apps.smartphones.digikala.requests.get")
    def test_preview_apply_and_recommendations(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"data": {"product": self.product}}
        call_command("sync_prices", source="digikala")
        self.assertEqual(self.phone.price_history.count(), 1)
        for _ in range(2):
            call_command("sync_prices", source="digikala", apply=True)
        self.assertEqual(self.phone.price_history.count(), 2)
        result = self.client.post(
            "/api/recommendations/preview/", {"max_price": 89000000}
        ).json()
        item = next(
            i for i in result["results"] if i["smartphone"]["id"] == self.phone.pk
        )
        self.assertEqual(item["latest_price"], 89000000)
        self.assertEqual(
            item["source_url"], "https://www.digikala.com/product/dkp-123/"
        )
        self.assertTrue(item["priced_at"])

    def test_identity(self):
        for key in ["Ultra", "Samsung", "256GB", "12GB"]:
            self.assertFalse(
                matches(
                    self.phone,
                    dict(
                        self.product, title_en=self.product["title_en"].replace(key, "")
                    ),
                )
            )
        self.assertFalse(
            matches(
                self.phone,
                dict(
                    self.product, title_en="Samsung Galaxy S25 Ultra Max 256GB 12GB RAM"
                ),
            )
        )

    @patch("apps.smartphones.digikala.requests.get")
    def test_invalid_offers(self, get):
        get.return_value.status_code = 200
        for changes in [
            {"id": 456},
            {"status": "out_of_stock"},
            {"default_variant": None},
            {"default_variant": {"price": {"selling_price": -10}}},
            {"default_variant": {"price": {"selling_price": 100, "currency": "USD"}}},
        ]:
            get.return_value.json.return_value = {
                "data": {"product": dict(self.product, **changes)}
            }
            with self.assertRaises(CommandError):
                call_command("sync_prices", source="digikala", apply=True)
        self.assertEqual(self.phone.price_history.count(), 1)

    @patch("apps.smartphones.digikala.requests.get")
    def test_discovery_only(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {
            "data": {"products": [dict(self.product, id=456)]}
        }
        call_command(
            "sync_prices", source="digikala", phone=self.phone.pk, discover=True
        )
        self.phone.refresh_from_db()
        self.assertEqual(self.phone.digikala_id, 123)
        self.assertEqual(self.phone.price_history.count(), 1)


class ZoomitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phone = Smartphone.objects.get(name="iPhone 17 Pro")

    def page(
        self, storage="256", ram="12", low=3000000000, model="Apple iPhone 17 Pro"
    ):
        import json

        product = {
            "@type": "Product",
            "url": "https://www.zoomit.ir/product/apple-iphone-17-pro/",
            "alternateName": model,
            "offers": {
                "availability": "https://schema.org/InStock",
                "lowPrice": low,
                "priceCurrency": "IRR",
            },
        }
        payload = {
            "product": {
                "slug": "apple-iphone-17-pro",
                "inStock": True,
                "scopes": [{"now": 300000000}, {"value": storage, "now": 350000000}],
            },
            "memory": f"256 گیگابایت / {ram} گیگابایت رم",
        }
        row = json.dumps(
            [1, json.dumps(payload, separators=(",", ":"), ensure_ascii=False)]
        )
        return f'<script type="application/ld+json">{json.dumps({"@graph":[product]})}</script><script>self.__next_f.push({row})</script>'

    @patch("apps.smartphones.zoomit.requests.get")
    def test_variant_price_and_source_filter(self, get):
        get.return_value.status_code = 200
        get.return_value.content = self.page().encode()
        call_command("sync_prices", phone=self.phone.pk, apply=True)
        get.assert_called_once_with(
            "https://www.zoomit.ir/product/apple-iphone-17-pro/",
            timeout=(5, 15),
            allow_redirects=False,
        )
        data = self.client.post(
            "/api/recommendations/preview/?sourced_only=1",
            {},
            content_type="application/json",
        ).json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["latest_price"], 350000000)

    def test_reject_ambiguous_prices(self):
        from .zoomit import parse

        for changes in (
            {"storage": "512"},
            {"ram": "16"},
            {"low": 300000000},
            {"model": "Apple iPhone 17 Pro Max"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse(self.phone, self.page(**changes))
