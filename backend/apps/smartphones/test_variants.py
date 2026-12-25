from datetime import timedelta
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .listings import parse_listing
from .models import Smartphone, VariantOffer
from .services import check_price
from .zoomit import memory_options


class VariantsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phone = Smartphone.objects.get(name="iPhone 17 Pro")

    def preview(self, **budget):
        return self.client.post(
            "/api/recommendations/preview/?available_only=1&ranking=value",
            budget,
            content_type="application/json",
        ).json()["results"]

    def sync(self, values):
        with patch("apps.smartphones.zoomit.quote", return_value=values):
            check_price(self.phone, "zoomit", apply=True)

    def test_select_offer_in_budget_and_keep_history_separate(self):
        self.sync({(12, 256): 300000000, (16, 512): 350000000})
        self.assertEqual(self.preview()[0]["smartphone"]["storage_gb"], 256)
        (item,) = self.preview(min_price=350000000)
        self.assertEqual(item["smartphone"]["ram_gb"], 16)
        self.assertEqual(item["smartphone"]["storage_gb"], 512)
        self.assertEqual(item["latest_price"], 350000000)
        self.assertEqual(item["smartphone"]["price_check"]["source"], "zoomit")
        self.assertAlmostEqual(
            item["value_score"], item["recommendation_score"] / 350, places=3
        )
        detail = self.client.get(f"/api/smartphones/{self.phone.pk}/").json()["data"]
        self.assertEqual(
            [v["offers"][0]["price"] for v in detail["variants"]],
            [300000000, 350000000],
        )
        self.assertEqual(detail["price_history"][0]["price"], 300000000)
        self.sync({(12, 256): None, (16, 512): 350000000})
        self.assertEqual(self.preview()[0]["smartphone"]["storage_gb"], 512)
        VariantOffer.objects.update(checked_at=timezone.now() - timedelta(days=2))
        self.assertEqual(self.preview(), [])

    def test_withdrawn_or_ambiguous_offers(self):
        self.sync({(16, 512): 350000000})
        self.assertEqual(len(self.preview()), 1)
        self.sync({(16, 512): None, (12, 512): None})
        self.assertEqual(self.preview(), [])
        self.assertEqual(memory_options("1 ترابایت / 12 گیگابایت رم"), {1024: {12}})

    def test_listing_parsers(self):
        link = '<a href="/p/61c2b75b-ecf7-47ce-90e3-e96d078b1fd4/x/">گوشی سامسونگ A17 4G | حافظه 128 رم 6 گیگابایت از ۷۳٫۵۰۰٫۰۰۰ تومان</a>'
        ((key, (amount, url)),) = parse_listing("torob", link)
        self.assertEqual(key, ("samsung-galaxy-a17-4g", 6, 128))
        self.assertEqual(amount, 73500000)
        self.assertTrue(url.startswith("https://torob.com/p/"))
        self.assertFalse(
            list(parse_listing("torob", link.replace("رم 6", "رم نامشخص")))
        )
        html = '<section><a href="/product-123/x">گوشی موبايل سامسونگ مدل Galaxy A07 4G ظرفیت 64 گیگابایت رم 4 گیگابایت</a>40,300,000 تومان <p class="line-through">42,000,000</p> تومان</section>'
        ((key, (amount, url)),) = parse_listing("technolife", html)
        self.assertEqual(key, ("samsung-galaxy-a07-4g", 4, 64))
        self.assertEqual(amount, 40300000)

    def test_benchmark_backfill(self):
        chip = self.phone.chipset
        chip.geekbench_single = None
        chip.geekbench_multi = 9000
        chip.antutu_score = 1800000
        chip.benchmark_url = ""
        chip.save()
        call_command("import_benchmarks", apply=True)
        chip.refresh_from_db()
        self.assertEqual(chip.geekbench_multi, 9834)
        self.assertIsNone(chip.antutu_score)
        self.assertTrue(chip.benchmark_url.startswith("https://www.zoomit.ir/"))

    def test_value_order(self):
        url = "/api/recommendations/preview/?ranking="
        for mode, field in [
            ("value", "value_score"),
            ("performance", "performance_per_million"),
        ]:
            result = self.client.post(
                url + mode, {}, content_type="application/json"
            ).json()["results"]
            scores = [item[field] for item in result]
            self.assertEqual(scores, sorted(scores, reverse=True))
