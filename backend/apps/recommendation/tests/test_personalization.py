from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient

from apps.accounts.models import User
from apps.smartphones.models import Smartphone, Favorite, PriceCheck, VariantOffer
from apps.smartphones.services import record_check
from apps.recommendation.scoring import camera_score
from apps.recommendation.models import SavedSearch, Feedback


class PersonalizationTests(APITestCase):
    preview = "/api/recommendations/preview/?available_only=1"
    history = "/api/recommendations/history/"

    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.a = User.objects.create_user(email="first@example.org")
        cls.b = User.objects.create_user(email="second@example.org")
        cls.phones = list(Smartphone.objects.order_by("pk"))
        # Controlled scores isolate ranking from hardware formula changes.
        for p, price, camera, battery in zip(
            cls.phones,
            [80, 100, 110, 111, 85],
            [35, 80, 95, 100, 40],
            [90, 30, 45, 45, 50],
        ):
            record_check(
                p,
                "zoomit",
                "available",
                amount=price * 1000000,
                url="https://www.zoomit.ir/product/x/",
            )
            Smartphone.objects.filter(pk=p.pk).update(
                camera_score=camera, battery_score=battery
            )
        cls.photo = dict(
            camera_weight=100,
            performance_weight=0,
            display_weight=0,
            battery_weight=0,
            max_price=100000000,
        )

    def test_explicit_stretch_and_boundaries(self):
        normal = self.client.post(self.preview, self.photo, format="json").json()
        self.assertNotIn("stretch", normal["picks"])
        self.assertEqual(normal["count"], 3)
        data = self.client.post(
            self.preview + "&stretch=1&page_size=1", self.photo, format="json"
        ).json()
        self.assertEqual(data["count"], 3)
        self.assertEqual(data["picks"]["best"]["latest_price"], 100000000)
        self.assertEqual(data["picks"]["stretch"]["latest_price"], 110000000)
        self.assertLess(data["picks"]["cheaper"]["latest_price"], 100000000)
        self.assertEqual(
            data["results"][0]["value_index"], normal["results"][0]["value_index"]
        )
        self.assertIn("دوربین", data["results"][0]["reasons"][0])
        self.assertTrue(data["results"][0]["caveats"])
        self.assertLess(data["results"][0]["coverage"], 100)
        self.assertEqual(
            self.client.post(
                self.preview + "&stretch=1&page_size=1&page=2", self.photo
            ).json()["picks"],
            {},
        )

    def test_only_better_verified_stretch_together_with_brand(self):
        pref = dict(
            self.photo,
            preferred_brand=self.phones[0].brand_id,
            camera_weight=0,
            battery_weight=100,
        )
        data = self.client.post(self.preview + "&stretch=1", pref).json()
        self.assertEqual(
            data["picks"]["preferred"]["smartphone"]["id"], self.phones[0].pk
        )
        self.assertNotIn("stretch", data["picks"])
        PriceCheck.objects.update(checked_at=timezone.now() - timedelta(days=2))
        VariantOffer.objects.update(checked_at=timezone.now() - timedelta(days=2))
        data = self.client.post(self.preview + "&stretch=1", pref).json()
        self.assertFalse(data["results"])
        self.assertFalse(data["picks"])

    def test_balanced_ranking_median_and_price_efficiency(self):
        data = self.client.post(self.preview + "&ranking=balanced", self.photo).json()
        scores = [r["balanced_score"] for r in data["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(sorted(r["value_index"] for r in data["results"])[1], 50)
        self.assertTrue(all(0 <= x <= 100 for x in scores))

    def test_private_feedback_reversible_and_respects_zero(self):
        p = self.phones[0]
        route = f"/api/recommendations/feedback/{p.pk}/"
        self.assertEqual(self.client.put(route, {"vote": 1}).status_code, 401)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.put(route, {"vote": 10}).status_code, 400)
        for vote in [1, -1, 1]:
            self.assertEqual(self.client.put(route, {"vote": vote}).status_code, 200)
        self.assertEqual(Feedback.objects.count(), 1)
        data = self.client.post(self.preview, {}).json()
        self.assertGreater(data["weights"]["battery"], data["weights"]["camera"])
        data = self.client.post(self.preview, self.photo).json()
        self.assertEqual(data["weights"]["battery"], 0)
        self.assertEqual(
            next(r for r in data["results"] if r["feedback"])["recommendation_score"],
            40,
        )
        self.client.force_authenticate(self.b)
        self.assertFalse(
            any(
                r["feedback"]
                for r in self.client.post(self.preview, {}).json()["results"]
            )
        )
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.put(route, {"vote": 0}).status_code, 200)
        self.assertFalse(Feedback.objects.exists())
        Favorite.objects.create(user=self.a, smartphone=p)
        self.assertGreater(
            self.client.post(self.preview, {}).json()["weights"]["battery"], 25
        )

    def test_saved_history_is_opt_in_private_and_deletable(self):
        self.client.force_authenticate(self.a)
        self.client.post(self.preview, self.photo)
        self.assertFalse(SavedSearch.objects.exists())
        created = self.client.post(
            self.history, {**self.photo, "results": [{"price": 1}]}, format="json"
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["results"][0]["price"], 100000000)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(self.history).json(), [])
        self.client.delete(self.history)
        self.client.force_authenticate(self.a)
        self.assertEqual(len(self.client.get(self.history).json()), 1)
        self.assertEqual(self.client.delete(self.history).status_code, 204)
        self.assertFalse(SavedSearch.objects.exists())

    def test_session_writes_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.a)
        self.assertEqual(client.post(self.history, self.photo).status_code, 403)
        self.assertEqual(
            client.put(
                f"/api/recommendations/feedback/{self.phones[0].pk}/", {"vote": 1}
            ).status_code,
            403,
        )

    def test_selfie_signal_and_diminishing_resolution_returns(self):
        p = self.phones[0]
        p.details = {}
        samples = []
        for mp in (25, 50, 75):
            p.main_camera_mp = mp
            samples.append(camera_score(p))
        self.assertGreater(samples[1] - samples[0], samples[2] - samples[1])
        p.details = {"selfie": "8 مگاپیکسل"}
        low = camera_score(p)
        p.details = {"selfie": "32 مگاپیکسل"}
        self.assertGreater(camera_score(p), low)
