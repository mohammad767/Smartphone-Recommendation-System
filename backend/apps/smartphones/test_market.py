from datetime import timedelta
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import override_settings
from django.utils import timezone
from redis import ConnectionError
from rest_framework.test import APITestCase, APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from .models import (
    Smartphone,
    PricePoint,
    PriceAlert,
    PriceNotification,
    SyncRun,
    VariantOffer,
)
from .services import check_price
from .public_cache import public_catalog


@override_settings(
    MIN_PHONE_PRICE=1
)  # small synthetic prices used in these UI fixtures
class MarketTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.a = User.objects.create_user("09111111111")
        cls.b = User.objects.create_user("09222222222")
        cls.phone = Smartphone.objects.get(name="iPhone 17 Pro")
        cls.primary = cls.phone.variants.get()
        cls.extra = cls.phone.variants.create(ram_gb=16, storage_gb=512)

    def sync(self, extra=150, primary=90, apply=True):
        with patch(
            "apps.smartphones.zoomit.quote",
            return_value={(12, 256): primary, (16, 512): extra},
        ):
            check_price(self.phone, "zoomit", apply=apply)

    def test_favorites_private_and_idempotent(self):
        path = f"/api/favorites/{self.phone.pk}/"
        self.assertEqual(self.client.put(path).status_code, 401)
        self.client.credentials(
            HTTP_AUTHORIZATION="Bearer " + str(AccessToken.for_user(self.a))
        )
        for _ in range(2):
            self.assertEqual(self.client.put(path).status_code, 204)
        self.assertIn("no-store", self.client.get("/api/favorites/")["Cache-Control"])
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get("/api/favorites/").json()["data"], [])
        self.client.delete(path)
        self.client.force_authenticate(self.a)
        self.assertEqual(len(self.client.get("/api/favorites/").json()["data"]), 1)
        self.client.delete(path)
        self.assertEqual(self.client.get("/api/favorites/").json()["data"], [])

    def test_alert_is_exact_private_and_fires_once(self):
        path = f"/api/alerts/{self.extra.pk}/"
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.put(path, {"target_price": 0}).status_code, 400)
        self.assertEqual(self.client.put(path, {"target_price": 120}).status_code, 200)
        self.sync()
        self.sync(extra=100, apply=False)
        self.sync(extra=None)
        self.assertFalse(PriceNotification.objects.exists())
        self.sync(extra=120)
        self.sync(extra=110)
        self.assertEqual(PriceNotification.objects.get().price, 120)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get("/api/alerts/").json()["data"], [])
        self.assertEqual(self.client.patch(path).status_code, 404)
        self.client.delete(path)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.patch(path).status_code, 204)
        (item,) = self.client.get("/api/alerts/").json()["data"]
        self.assertTrue(item["notification"]["read"])
        self.client.put(path, {"target_price": 120})
        self.assertTrue(PriceNotification.objects.exists())
        self.client.put(path, {"target_price": 100})
        self.assertFalse(PriceNotification.objects.exists())
        self.client.delete(path)
        self.assertFalse(PriceAlert.objects.exists())

    def test_history_and_memory_filters(self):
        self.sync()
        self.sync()
        self.sync(extra=125)
        data = self.client.get(f"/api/variants/{self.extra.pk}/history/").json()["data"]
        self.assertEqual([x["price"] for x in data], [150, 125])
        self.assertEqual(PricePoint.objects.filter(variant=self.primary).count(), 1)
        path = "/api/smartphones/?available_only=1&q=apple+pro&min_ram=16&min_storage=512&max_price=125&sort=price"
        (row,) = self.client.get(path).json()["data"]
        self.assertEqual(
            (row["ram_gb"], row["storage_gb"], row["latest_price"]), (16, 512, 125)
        )
        self.assertEqual(self.client.get(path + "&min_price=130").status_code, 400)
        VariantOffer.objects.update(checked_at=timezone.now() - timedelta(days=2))
        self.assertEqual(self.client.get(path).json()["data"], [])

    def test_similar_excludes_self_and_stale(self):
        self.sync()
        path = f"/api/smartphones/{self.phone.pk}/similar/"
        self.assertEqual(self.client.get(path).json()["data"], [])
        items = self.client.get(path + "?available_only=0&limit=2").json()["data"]
        self.assertEqual(len(items), 2)
        self.assertNotIn(self.phone.pk, [r["id"] for r in items])
        self.assertGreaterEqual(items[0]["similarity"], items[1]["similarity"])

    @patch("apps.smartphones.listings.requests.get")
    def test_listing_sync_records_changes_and_alerts(self, get):
        self.phone.brand = Smartphone.objects.get(name="Galaxy S25 Ultra").brand
        self.phone.name = "Samsung Galaxy A17 4G"
        self.phone.save()
        variant = self.phone.variants.get()
        PriceAlert.objects.create(user=self.a, variant=variant, target_price=74000000)
        get.return_value.status_code = 200
        get.return_value.content = '<a href="/p/61c2b75b-ecf7-47ce-90e3-e96d078b1fd4/x/">گوشی سامسونگ A17 4G | حافظه 256 رم 12 گیگابایت از ۷۳٫۵۰۰٫۰۰۰ تومان</a>'.encode()
        call_command("sync_prices", source="torob", apply=True)
        self.assertEqual(PriceNotification.objects.get().source, "torob")
        self.assertEqual(PricePoint.objects.get().price, 73500000)
        self.assertEqual(SyncRun.objects.get().status, "success")
        get.return_value.status_code = 403
        with self.assertRaises(CommandError):
            call_command("sync_prices", source="torob", apply=True)
        self.assertTrue(SyncRun.objects.filter(status="failed").exists())

    def test_dashboard_and_session_csrf(self):
        self.sync()
        path = "/admin/market/"
        self.assertEqual(self.client.get(path).status_code, 302)
        c = APIClient(enforce_csrf_checks=True)
        c.force_login(self.a)
        self.assertEqual(c.get(path).status_code, 302)
        self.a.is_staff = True
        self.a.save()
        self.assertContains(c.get(path), "پایش قیمت")
        url = f"/api/favorites/{self.phone.pk}/"
        self.assertEqual(c.put(url).status_code, 403)
        self.assertContains(c.get("/market/"), "بازار گوشی")
        self.assertEqual(
            c.put(url, HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value).status_code, 204
        )

    @override_settings(CATALOG_REDIS_URL="redis://example.invalid/1")
    @patch("apps.smartphones.public_cache.client")
    def test_public_cache_hit_invalidation_and_failure(self, client):
        store = {}
        db = client.return_value
        db.get.side_effect = store.get
        db.setex.side_effect = lambda key, ttl, data: store.update({key: data})
        db.set.side_effect = lambda key, value: store.update({key: value.encode()})
        with patch("apps.smartphones.public_cache.transaction.get_connection") as conn:
            conn.return_value.in_atomic_block = False
            build = lambda: {"data": []}
            self.assertEqual(public_catalog({}, build)["X-Catalog-Cache"], "MISS")
            self.assertEqual(public_catalog({}, build)["X-Catalog-Cache"], "HIT")
            self.assertEqual(
                public_catalog({"brand": "X"}, build)["X-Catalog-Cache"], "MISS"
            )
        with self.captureOnCommitCallbacks(execute=True):
            self.sync()
        db.set.assert_called()
        with patch("apps.smartphones.public_cache.transaction.get_connection") as conn:
            conn.return_value.in_atomic_block = False
            self.assertEqual(public_catalog({}, build)["X-Catalog-Cache"], "MISS")
            db.get.side_effect = ConnectionError()
            self.assertEqual(public_catalog({}, build).data, {"data": []})

    def test_exact_persian_variant_and_budget(self):
        self.sync()
        path = "/api/smartphones/"

        def find(q, **params):
            return self.client.get(
                path, {"q": q, "available_only": 1, **params}
            ).json()["data"]

        for q in [
            "آیفون ۱۷ پرو ۵۱۲ گیگ",
            "Apple iphone17 pro RAM16 512GB",
            "iPhone A19 16GB RAM 512GB",
            "اپل آيفون ١٧ رم ١٦ حافظه ٥١٢",
        ]:
            (row,) = find(q)
            self.assertEqual(
                (row["ram_gb"], row["storage_gb"], row["latest_price"]), (16, 512, 150)
            )
        self.assertEqual(find("آیفون ۱۷ رم ۱۲ ۵۱۲ گیگ"), [])
        self.assertEqual(find("آیفون ۱۷ ۵۱۲ گیگ", max_price=100), [])
        self.assertEqual(find("آیفون ۷"), [])
        self.assertEqual(find("آیفون ۱۷ ۲۵۶ گیگ", min_storage=512), [])
        self.assertEqual(self.client.get(path, {"q": "رم ۸ رم ۱۲"}).status_code, 400)

    def test_personal_search_is_private_and_respects_intent(self):
        from apps.users.models import UserPreference
        from .services import record_check

        self.sync()
        other = Smartphone.objects.get(name="Galaxy S25 Ultra")
        record_check(
            other,
            "zoomit",
            "available",
            amount=100,
            url="https://www.zoomit.ir/product/x/",
        )
        Smartphone.objects.filter(pk=self.phone.pk).update(
            camera_score=95, battery_score=10
        )
        Smartphone.objects.filter(pk=other.pk).update(camera_score=20, battery_score=90)
        url = "/api/smartphones/?available_only=1&sort=personal"
        self.assertEqual(self.client.get(url).status_code, 401)
        for user, camera, expected in [(self.a, 100, self.phone), (self.b, 0, other)]:
            UserPreference.objects.create(
                user=user,
                camera_weight=camera,
                battery_weight=100 - camera,
                performance_weight=0,
                display_weight=0,
            )
            client = APIClient()
            client.force_login(user)
            with patch("apps.smartphones.views.public_catalog") as cache:
                response = client.get(url)
                cache.assert_not_called()
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response.json()["data"][0]["id"], expected.pk)
            self.assertEqual(
                client.get(url + "&q=عکاسی").json()["data"][0]["id"], self.phone.pk
            )

    def test_search_intent_and_rank_one(self):
        path = "/api/smartphones/"
        for query, name in [
            ("سامسونگ گلکسی اس۲۵ اولترا", "Galaxy S25 Ultra"),
            ("آیفون۱۷پرو", "iPhone 17 Pro"),
            ("گوگل پیکسل ۱۰ پرو", "Pixel 10 Pro"),
            ("شیائومی ۱۵ پرو", "Xiaomi 15 Pro"),
            ("وان پلاس ۱۳", "OnePlus 13"),
        ]:
            with self.subTest(query=query):
                rows = self.client.get(path, {"q": query}).json()["data"]
                self.assertEqual(rows[0]["name"], name)
        from .search import CatalogFilters

        filters = CatalogFilters(data={"q": "گوشی گیمینگ تا ۸۰٫۵ میلیون تومان"})
        self.assertTrue(filters.is_valid())
        self.assertEqual(filters.validated_data["max_price"], 80500000)
        results = self.client.get(
            path, {"q": "گوشی گیمینگ تا ۸۰٫۵ میلیون تومان"}
        ).json()["data"]
        self.assertTrue(results)
        self.assertTrue(all(p["latest_price"] <= 80500000 for p in results))
        self.assertEqual(
            self.client.get(path, {"q": "گیمینگ تا ۸۰ میلیون", "max_price": 1}).json()[
                "data"
            ],
            [],
        )
