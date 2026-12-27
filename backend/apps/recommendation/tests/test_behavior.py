from datetime import timedelta
from math import log2
from types import SimpleNamespace
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from apps.accounts.models import User
from apps.smartphones.models import Smartphone, Favorite
from apps.smartphones.services import record_check
from apps.recommendation.behavior import diversify
from apps.recommendation.evaluation import metrics, evaluate
from apps.recommendation.models import Interaction
from apps.recommendation.tasks import expire_interactions


class BehaviorTests(APITestCase):
    url = "/api/recommendations/behavior/"
    preview = "/api/recommendations/preview/?available_only=1"

    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.a = User.objects.create_user(email="first@example.org")
        cls.b = User.objects.create_user(email="second@example.org")
        cls.phones = list(Smartphone.objects.order_by("pk"))
        for i, p in enumerate(cls.phones):
            record_check(
                p,
                "zoomit",
                "available",
                amount=(40 + 10 * i) * 1000000,
                url="https://www.zoomit.ir/product/x/",
            )

    def enable(self):
        self.client.force_authenticate(self.a)
        self.assertTrue(
            self.client.put(self.url, {"enabled": True}, format="json").json()[
                "enabled"
            ]
        )

    def test_opt_in_isolation_validation_consent_and_expiry(self):
        pk = self.phones[0].pk
        data = {"kind": "view", "ids": [pk]}
        self.assertEqual(
            self.client.post(self.url, data, format="json").status_code, 401
        )
        self.client.force_authenticate(self.a)
        self.client.post(self.url, data, format="json")
        self.client.post(self.preview, {})
        self.assertFalse(Interaction.objects.exists())
        self.enable()
        for invalid in [
            {"kind": "like", "ids": [pk]},
            {"kind": "compare", "ids": [pk, pk]},
            {"kind": "view", "ids": []},
        ]:
            self.assertEqual(
                self.client.post(self.url, invalid, format="json").status_code, 400
            )
        for _ in range(2):
            self.assertEqual(
                self.client.post(self.url, data, format="json").status_code, 204
            )
        self.assertEqual(Interaction.objects.get().price, 40000000)
        self.client.force_authenticate(self.b)
        self.assertEqual(self.client.get(self.url).json()["count"], 0)
        self.client.delete(self.url)
        self.assertEqual(Interaction.objects.count(), 1)
        self.client.force_authenticate(self.a)
        Interaction.objects.update(created_at=timezone.now() - timedelta(days=91))
        expire_interactions.run()
        self.assertFalse(Interaction.objects.exists())
        csrf = APIClient(enforce_csrf_checks=True)
        csrf.force_login(self.a)
        self.assertEqual(
            csrf.put(self.url, {"enabled": True}, format="json").status_code, 403
        )

    def test_context_vote_override_budget_and_opt_out(self):
        self.enable()
        ids = [p.pk for p in self.phones[:2]]
        self.client.post(self.url, {"kind": "compare", "ids": ids}, format="json")

        def preview():
            return self.client.post(self.preview, {"max_price": 50000000}).json()

        data = preview()
        self.assertEqual(data["learning"]["session_models"], 2)
        self.assertEqual(data["count"], 2)
        self.assertTrue(
            any("نزدیکی" in reason for r in data["results"] for reason in r["reasons"])
        )
        self.client.put(f"/api/favorites/{ids[0]}/")
        self.client.put(
            f"/api/alerts/{self.phones[0].variants.first().pk}/", {"target_price": 1}
        )
        self.assertTrue(Interaction.objects.filter(kind="alert").exists())
        self.client.put(f"/api/recommendations/feedback/{ids[0]}/", {"vote": -1})
        self.assertEqual(preview()["learning"]["session_models"], 1)
        Interaction.objects.update(created_at=timezone.now() - timedelta(minutes=31))
        self.assertEqual(preview()["learning"]["session_models"], 0)
        self.client.put(
            "/api/recommendations/learning/", {"enabled": False}, format="json"
        )
        n = Interaction.objects.count()
        self.assertEqual(preview()["learning"]["interactions"], 0)
        self.assertEqual(Interaction.objects.count(), n)
        self.client.put(self.url, {"enabled": False}, format="json")
        self.assertFalse(Interaction.objects.exists())
        self.assertTrue(Favorite.objects.exists())

    def test_temporal_ordered_metrics(self):
        self.assertEqual(
            metrics([1, 2, 3, 4, 5, 6], {2, 6}),
            (0.5, (1 / log2(3)) / (1 + 1 / log2(3))),
        )
        self.assertIsNone(evaluate()["Recall@5"])
        self.enable()
        data = self.client.post(self.preview, {}).json()
        pk = data["results"][1]["smartphone"]["id"]
        self.client.put(f"/api/favorites/{pk}/")
        self.assertEqual(evaluate()["slates"], 0)
        now = timezone.now()
        Interaction.objects.filter(kind="slate").update(
            created_at=now - timedelta(hours=26)
        )
        self.assertEqual(evaluate()["labeled"], 0)
        Interaction.objects.filter(kind="favorite").update(
            created_at=now - timedelta(hours=25)
        )
        result = evaluate()
        self.assertEqual(result["Recall@5"], 1)
        self.assertAlmostEqual(result["NDCG@5"], 1 / log2(3))
        self.assertEqual(result["outside_budget"], 0)
        self.client.delete(self.url)
        self.assertEqual(evaluate()["slates"], 0)

    def test_diversity_only_breaks_near_ties_after_winner(self):
        rows = [
            dict(score=s, smartphone=SimpleNamespace(brand_id=b))
            for s, b in [(100, 1), (99, 1), (98, 1), (97, 2), (80, 3)]
        ]
        self.assertEqual([x["score"] for x in diversify(rows)], [100, 99, 97, 98, 80])
