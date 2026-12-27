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

    def test_priority_learning_changes_order_without_moving_budget(self):
        from apps.recommendation.models import LearningProfile

        self.client.force_authenticate(self.a)
        neutral = dict(self.photo, camera_weight=50, battery_weight=50)

        def preview(body=neutral):
            return self.client.post(self.preview, body).json()

        first = preview()
        self.assertEqual(first["results"][0]["smartphone"]["id"], self.phones[0].pk)
        self.assertFalse(LearningProfile.objects.exists())
        self.assertEqual(
            self.client.post("/user/preferences/", self.photo).status_code, 200
        )
        self.client.patch("/user/preferences/", {"max_price": 120000000})
        learned = preview()
        self.assertEqual(learned["learning"]["preferences"], 1)
        self.assertEqual(learned["learning"]["base"]["camera"], 50)
        self.assertGreater(learned["weights"]["camera"], 50)
        self.assertEqual(learned["weights"]["display"], 0)
        self.assertEqual(learned["results"][0]["smartphone"]["id"], self.phones[1].pk)
        self.assertTrue(all(r["latest_price"] <= 100000000 for r in learned["results"]))
        manual = preview(dict(neutral, battery_weight=51))
        self.assertGreater(manual["weights"]["battery"], manual["weights"]["camera"])
        self.client.force_authenticate(self.b)
        self.assertEqual(preview(), first)
        self.client.force_authenticate(None)
        self.assertEqual(preview()["weights"], first["weights"])

    def test_recent_choices_outweigh_older_changes_and_expire(self):
        from unittest.mock import patch

        self.client.force_authenticate(self.a)
        now = timezone.now()
        with patch("django.utils.timezone.now", return_value=now - timedelta(days=60)):
            self.client.post("/user/preferences/", self.photo)
        self.client.patch(
            "/user/preferences/", {"battery_weight": 100, "camera_weight": 0}
        )
        data = self.client.post(self.preview, {}).json()
        self.assertEqual(data["learning"]["preferences"], 2)
        self.assertGreater(data["weights"]["battery"], data["weights"]["camera"])
        with patch("django.utils.timezone.now", return_value=now + timedelta(days=181)):
            data = self.client.post(self.preview, {}).json()
        self.assertEqual(data["weights"]["battery"], 25)
        self.assertEqual(data["learning"]["preferences"], 0)

    def test_history_dedup_deletion_and_reset(self):
        from apps.recommendation.models import LearningProfile

        controls = "/api/recommendations/learning/"
        self.assertEqual(self.client.delete(controls).status_code, 401)
        self.client.force_authenticate(self.a)

        def preview():
            return self.client.post(self.preview, {}).json()

        for _ in range(2):
            self.client.post(self.history, self.photo)
        self.assertEqual(preview()["learning"]["searches"], 1)
        self.assertGreater(preview()["weights"]["camera"], 25)
        self.client.delete(self.history)
        self.assertEqual(preview()["weights"]["camera"], 25)
        self.client.post("/user/preferences/", self.photo)
        self.client.post(self.history, self.photo)
        p = self.phones[0]
        Favorite.objects.create(user=self.a, smartphone=p)
        Feedback.objects.create(user=self.a, smartphone=p, vote=-1)
        active = preview()
        self.assertEqual(active["learning"]["favorites"], 0)
        self.assertEqual(active["learning"]["votes"], 1)
        self.assertEqual(
            active["learning"]["preferences"] + active["learning"]["searches"], 1
        )
        self.assertEqual(
            self.client.put(controls, {"enabled": False}, format="json").status_code,
            200,
        )
        self.assertFalse(preview()["learning"]["enabled"])
        self.assertEqual(preview()["weights"]["camera"], 25)
        self.assertFalse(any(r["feedback"] for r in preview()["results"]))
        self.client.patch("/user/preferences/", {"battery_weight": 80})
        self.assertEqual(len(LearningProfile.objects.get().priorities), 1)
        self.client.put(controls, {"enabled": True}, format="json")
        self.assertEqual(preview()["learning"], active["learning"])
        self.assertEqual(self.client.delete(controls).status_code, 204)
        result = preview()
        self.assertEqual(result["weights"], result["learning"]["base"])
        self.assertFalse(any(r["feedback"] for r in result["results"]))
        self.assertTrue(Favorite.objects.exists())
        self.assertTrue(SavedSearch.objects.exists())
        self.assertEqual(LearningProfile.objects.get().priorities, [])
        self.client.patch("/user/preferences/", {"battery_weight": 90})
        self.assertEqual(preview()["learning"]["preferences"], 1)

    def test_existing_settings_survive_toggle_but_not_reset(self):
        from apps.users.models import UserPreference

        UserPreference.objects.create(user=self.a, **self.photo)
        controls = "/api/recommendations/learning/"
        self.client.force_authenticate(self.a)
        original = self.client.post(self.preview, {}).json()["weights"]
        self.assertGreater(original["camera"], 25)
        for enabled in (False, True):
            self.client.put(controls, {"enabled": enabled}, format="json")
        self.assertEqual(self.client.post(self.preview, {}).json()["weights"], original)
        self.client.delete(controls)
        self.assertEqual(
            self.client.post(self.preview, {}).json()["weights"]["camera"], 25
        )
        self.assertTrue(UserPreference.objects.filter(user=self.a).exists())
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.a)
        self.assertEqual(client.delete(controls).status_code, 403)
        self.assertEqual(
            client.put(controls, {"enabled": False}, format="json").status_code, 403
        )

    def test_learning_retains_twenty_changes_and_ignores_invalid_writes(self):
        from apps.recommendation.models import LearningProfile

        self.client.force_authenticate(self.a)
        url = "/user/preferences/"
        self.client.post(url, self.photo)
        for weight in range(1, 23):
            self.assertEqual(
                self.client.patch(url, {"display_weight": weight}).status_code, 200
            )
        self.assertEqual(
            self.client.patch(url, {"display_weight": 101}).status_code, 400
        )
        samples = LearningProfile.objects.get(user=self.a).priorities
        self.assertEqual(len(samples), 20)
        self.assertAlmostEqual(samples[-1]["weights"]["display"], 22 / 122)

    def test_daily_first_budget_makes_verified_prices_actionable(self):
        # First budget button, everyday use and no brand preference.
        body = dict(
            max_price=60000000,
            min_price=None,
            preferred_brand=None,
            performance_weight=50,
            camera_weight=50,
            battery_weight=50,
            display_weight=50,
        )

        def preview():
            return self.client.post(self.preview, body, format="json").json()

        empty = preview()
        self.assertEqual(empty["count"], 0)
        self.assertEqual(
            empty["empty_hint"], {"reason": "budget", "lowest_price": 80000000}
        )
        self.assertFalse(empty["picks"])
        record_check(
            self.phones[0],
            "zoomit",
            "available",
            amount=60000000,
            url="https://www.zoomit.ir/product/x/",
        )
        priced = preview()
        self.assertEqual(priced["count"], 1)
        self.assertEqual(priced["results"][0]["latest_price"], 60000000)
        self.assertNotIn("empty_hint", priced)
        old = timezone.now() - timedelta(hours=25)
        PriceCheck.objects.update(checked_at=old)
        VariantOffer.objects.update(checked_at=old)
        stale = preview()
        self.assertEqual(
            stale["empty_hint"], {"reason": "no_fresh_prices", "lowest_price": None}
        )
        self.assertFalse(stale["results"])
        self.assertFalse(stale["picks"])
        body["max_price"] = None
        self.assertEqual(preview()["empty_hint"]["reason"], "no_fresh_prices")
        Smartphone.objects.all().delete()
        self.assertEqual(preview()["empty_hint"]["reason"], "empty_catalog")

    def test_partial_refresh_does_not_mix_specs_with_prices(self):
        from apps.smartphones.models import SyncRun

        body = dict(self.photo, max_price=60000000)
        url = self.preview + "&include_specs=1&ranking=value"
        # Two priced phones, neither below 60M. Other phones have sample history.
        PriceCheck.objects.filter(smartphone__in=self.phones[2:]).delete()
        run = SyncRun.objects.create(source="zoomit")
        response = self.client.post(url, body).json()
        self.assertTrue(response["sync_running"])
        self.assertEqual(response["count"], 0)
        self.assertFalse(response["picks"])
        self.assertFalse(response["results"])
        specs = response["spec_suggestions"]
        self.assertEqual(
            [x["smartphone"]["id"] for x in specs],
            [p.pk for p in (self.phones[3], self.phones[2], self.phones[4])],
        )
        self.assertEqual(specs[0]["recommendation_score"], 100)
        self.assertIn("دوربین", specs[0]["reasons"][0])
        for item in specs:
            self.assertEqual(
                set(item), {"smartphone", "recommendation_score", "reasons", "caveats"}
            )
            self.assertFalse(
                {"latest_price", "source_url", "price_check"} & set(item["smartphone"])
            )
        self.assertNotIn(
            "spec_suggestions", self.client.post(self.preview, body).json()
        )
        self.assertNotIn(
            "spec_suggestions", self.client.post(url + "&sourced_only=1", body).json()
        )
        SyncRun.objects.filter(pk=run.pk).update(
            started_at=timezone.now() - timedelta(hours=2)
        )
        self.assertFalse(self.client.post(url, body).json()["sync_running"])
        record_check(
            self.phones[2],
            "zoomit",
            "available",
            amount=60000000,
            url="https://www.zoomit.ir/product/x/",
        )
        priced = self.client.post(url, body).json()
        self.assertEqual(priced["count"], 1)
        self.assertEqual(priced["results"][0]["latest_price"], 60000000)
        self.assertNotIn("spec_suggestions", priced)
        self.assertNotIn("sync_running", priced)

    def test_expired_prices_only_veto_recent_out_of_range_models(self):
        old = timezone.now() - timedelta(hours=25)
        PriceCheck.objects.update(checked_at=old)
        record_check(self.phones[0], "zoomit", "out_of_stock")
        url = self.preview + "&include_specs=1"
        body = dict(self.photo, min_price=90000000)
        data = self.client.post(url, body).json()
        self.assertEqual(data["empty_hint"]["reason"], "no_fresh_prices")
        self.assertEqual(
            [x["smartphone"]["id"] for x in data["spec_suggestions"]],
            [self.phones[1].pk],
        )
        self.assertFalse(data["results"])
        offer = VariantOffer.objects.create(
            variant=self.phones[3].variants.first(),
            price=95000000,
            source="torob",
            source_url="https://torob.com/p/x/",
            checked_at=old,
        )
        specs = self.client.post(url, body).json()["spec_suggestions"]
        self.assertEqual(specs[0]["smartphone"]["id"], self.phones[3].pk)
        VariantOffer.objects.filter(pk=offer.pk).update(
            checked_at=timezone.now(), price=120000000
        )
        specs = self.client.post(url, body).json()["spec_suggestions"]
        self.assertEqual(len(specs), 1)
        self.assertEqual(specs[0]["smartphone"]["id"], self.phones[1].pk)
        PriceCheck.objects.filter(status="available").delete()
        self.client.force_authenticate(self.a)
        saved = self.client.post(self.history, body).json()
        self.assertEqual(saved["results"], [])
        specs = self.client.post(url, body).json()["spec_suggestions"]
        self.assertNotIn(self.phones[0].pk, [x["smartphone"]["id"] for x in specs])
        Smartphone.objects.all().delete()
        self.assertEqual(self.client.post(url, body).json()["spec_suggestions"], [])

    def test_expired_variant_in_budget_precedes_unknown_flagships(self):
        PriceCheck.objects.all().delete()
        variant, _ = self.phones[0].variants.get_or_create(ram_gb=8, storage_gb=128)
        offer = VariantOffer.objects.create(
            variant=variant,
            price=55000000,
            source="torob",
            source_url="https://torob.com/p/x/",
            checked_at=timezone.now() - timedelta(days=2),
        )

        def suggestions():
            data = self.client.post(
                self.preview + "&include_specs=1", dict(self.photo, max_price=60000000)
            ).json()
            self.assertEqual(data["count"], 0)
            return data["spec_suggestions"]

        items = suggestions()
        self.assertEqual(len(items), 4)
        phone = items[0]["smartphone"]
        self.assertEqual(
            (phone["id"], phone["ram_gb"], phone["storage_gb"]),
            (self.phones[0].pk, 8, 128),
        )
        self.assertNotIn("latest_price", items[0])
        VariantOffer.objects.filter(pk=offer.pk).update(
            checked_at=timezone.now() - timedelta(days=8)
        )
        self.assertEqual(suggestions()[0]["smartphone"]["id"], self.phones[3].pk)
