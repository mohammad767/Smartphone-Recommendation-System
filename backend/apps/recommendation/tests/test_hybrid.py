from datetime import timedelta
from unittest.mock import patch
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.smartphones.models import Smartphone
from apps.smartphones.services import record_check
from apps.recommendation.collaborative import neighbors
from apps.recommendation.models import (
    LearningProfile,
    Interaction,
    HybridPrediction,
    HybridState,
)
from apps.recommendation.training import (
    train,
    training_matrix,
    invalidate,
    fit,
    winner,
    bonuses_for,
)
from apps.recommendation.tasks import train_hybrid


class HybridTests(APITestCase):
    url = "/api/recommendations/behavior/"

    @classmethod
    def setUpTestData(cls):
        call_command("create_smartphone_data")
        cls.phones = list(Smartphone.objects.order_by("pk"))
        cls.a = User.objects.create_user(email="a@example.org")

    def test_sparse_and_bpr_pair_training(self):
        matrix = {
            1: {1: 1, 2: 0.8, 4: 0.15},
            2: {1: 1, 2: 0.8, 3: 1},
            3: {1: 1, 2: 0.8, 3: 0.8},
        }
        self.assertFalse(neighbors(matrix)[1])
        matrix[4] = {1: 1, 2: 1, 3: 0.6}
        models = fit(matrix)
        self.assertEqual(models, fit(matrix))
        for scores in models.values():
            self.assertEqual(set(scores[1]), {3})
            self.assertTrue(0 < scores[1][3] <= 3)
        scores = {
            "content": {"Recall@5": 1, "NDCG@5": 0.4},
            "bpr": {"Recall@5": 0.9, "NDCG@5": 0.9},
        }
        self.assertIsNone(winner(scores, 100, 30))
        scores["bpr"]["Recall@5"] = 1
        self.assertIsNone(winner(scores, 29, 30))
        self.assertIsNone(winner(scores, 100, 9))
        self.assertEqual(winner(scores, 30, 10), "bpr")

    def test_shared_opt_in_nonretroactive_reset_and_expiry(self):
        self.client.force_authenticate(self.a)
        self.client.put(self.url, {"enabled": True}, format="json")
        payload = {"kind": "compare", "ids": [p.pk for p in self.phones[:2]]}
        self.client.post(self.url, payload, format="json")
        self.client.put(
            self.url, {"enabled": True, "collaborative": True}, format="json"
        )
        self.assertFalse(training_matrix(timezone.now()))
        self.assertFalse(train(publish=True)["published"])
        payload["ids"] = [p.pk for p in self.phones[2:]]
        self.client.post(self.url, payload, format="json")
        self.assertEqual(
            set(training_matrix(timezone.now())[self.a.pk]), set(payload["ids"])
        )
        HybridPrediction.objects.create(
            user=self.a, bonuses={"1": 3}, trained_at=timezone.now() - timedelta(days=2)
        )
        self.assertFalse(bonuses_for(self.a))
        self.client.put(
            self.url, {"enabled": True, "collaborative": False}, format="json"
        )
        self.assertFalse(HybridPrediction.objects.exists())
        self.assertFalse(training_matrix(timezone.now()))
        self.assertTrue(Interaction.objects.exists())

    def test_real_pipeline_on_synthetic_temporal_holdout(self):
        now = timezone.now()
        a, b, c, d, e = self.phones
        # 10 validation users, 3 independent neighbors and one cold holdout recipient.
        users = [User.objects.create_user(email=f"u{i}@example.org") for i in range(14)]
        for idx, u in enumerate(users):
            LearningProfile.objects.create(
                user=u,
                behavior_enabled=True,
                collaborative_since=now - timedelta(days=40),
            )
            for p in ([a, b, c, d, e] if 10 <= idx < 13 else [a, b]):
                Interaction.objects.create(user=u, smartphone=p, kind="like")
        Interaction.objects.update(created_at=now - timedelta(days=20))
        for u in users[:10]:
            for day, target in zip((10, 7, 4), (c, d, e)):
                pool = [a, b] + [p for p in (c, d, e) if p != target] + [target]
                rows = [
                    [p.pk, 80 - i * 0.01, 40000000, p.brand_id]
                    for i, p in enumerate(pool)
                ]
                slate = Interaction.objects.create(
                    user=u,
                    kind="slate",
                    slate={"rows": rows, "ranking": "score", "shown": 5},
                )
                future = Interaction.objects.create(
                    user=u, kind="favorite", smartphone=target
                )
                Interaction.objects.filter(pk=slate.pk).update(
                    created_at=now - timedelta(days=day)
                )
                Interaction.objects.filter(pk=future.pk).update(
                    created_at=now - timedelta(days=day) + timedelta(hours=1)
                )
        report = train()
        self.assertFalse(HybridState.objects.exists())
        self.assertEqual(report["labeled"], 30)
        self.assertEqual(report["selected"], "neighbors")
        self.assertGreater(
            report["metrics"]["neighbors"]["NDCG@5"],
            report["metrics"]["content"]["NDCG@5"],
        )
        self.assertTrue(train_hybrid.run()["published"])
        self.assertTrue(bonuses_for(users[-1]))
        self.assertFalse(bonuses_for(users[0]))
        self.client.force_authenticate(users[-1])
        self.client.delete(self.url)
        self.assertFalse(HybridPrediction.objects.exists())
        with patch(
            "apps.recommendation.training.compare",
            side_effect=lambda *args: (invalidate(), {})[1],
        ), patch("apps.recommendation.training.winner", return_value=None):
            self.assertEqual(train(publish=True)["reason"], "data_changed")

    def test_serving_does_not_override_budget_dislikes_or_share_scores(self):
        self.client.force_authenticate(self.a)
        self.client.put(
            self.url, {"enabled": True, "collaborative": True}, format="json"
        )
        for i, p in enumerate(self.phones):
            record_check(
                p,
                "zoomit",
                "available",
                amount=(40 + 10 * i) * 1000000,
                url="https://www.zoomit.ir/product/x/",
            )
        p = self.phones[0]
        HybridPrediction.objects.create(
            user=self.a,
            bonuses={str(x.pk): 3 for x in self.phones},
            trained_at=timezone.now(),
        )

        def preview():
            data = self.client.post(
                "/api/recommendations/preview/?available_only=1",
                {"max_price": 40000000},
            ).json()
            self.assertEqual(data["count"], 1)
            return data["results"][0]["reasons"]

        self.assertIn("مشابه", " ".join(preview()))
        self.client.put(f"/api/recommendations/feedback/{p.pk}/", {"vote": -1})
        self.assertNotIn("مشابه", " ".join(preview()))
        self.client.force_authenticate(None)
        self.assertNotIn("مشابه", " ".join(preview()))
        self.a.delete()
        self.assertFalse(HybridPrediction.objects.exists())
