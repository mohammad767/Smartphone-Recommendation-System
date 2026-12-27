from django.db import transaction
from django.utils import timezone
from .learning import learn
from .behavior import log_results, record, WINDOW
from .training import invalidate
from .models import Interaction
from .serializers import BehaviorInputSerializer, BehaviorSettingsSerializer
from drf_spectacular.utils import extend_schema, extend_schema_view
from config.api_docs import available
from drf_spectacular.utils import OpenApiParameter
from .serializers import RecommendationPageSerializer, SpecSuggestionSerializer
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.pagination import PageNumberPagination

from apps.smartphones.models import Smartphone
from .serializers import RecommendationSerializer
from django.shortcuts import get_object_or_404
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication
from .engine import report, spec_suggestions
from .price_filter import empty_market_hint, market_refresh_running
from .models import Feedback, LearningProfile, SavedSearch
from .serializers import (
    FeedbackSerializer,
    LearningSettingsSerializer,
    SavedSearchSerializer,
)
from apps.users.models import UserPreference
from apps.users.serializers import UserPreferenceWriteSerializer
from .scoring import calculate_and_save_scores_bulk


filters = [
    available,
    OpenApiParameter(
        "ranking", str, enum=["score", "value", "performance", "balanced"]
    ),
    OpenApiParameter("stretch", int, enum=[0, 1]),
    OpenApiParameter("sourced_only", int),
    OpenApiParameter(
        "include_specs",
        int,
        enum=[0, 1],
        description="Separate unpriced suggestions on empty available_only searches. No budget or availability guarantee.",
    ),
    OpenApiParameter("page", int),
    OpenApiParameter("page_size", int),
]


class RecommendationPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


@extend_schema_view(
    patch=extend_schema(
        request=None,
        responses={
            200: {"type": "object", "properties": {"message": {"type": "string"}}}
        },
    )
)
class CalculateScore(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request):
        phones = list(Smartphone.objects.select_related("chipset").all())
        calculate_and_save_scores_bulk(phones)
        return Response(
            {"message": f"Scores recalculated for {len(phones)} phones"},
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    get=extend_schema(parameters=filters, responses=RecommendationPageSerializer)
)
class RecommendationAPIView(APIView):
    permission_classes = [IsAuthenticated]

    authentication_classes = [JWTAuthentication, SessionAuthentication]

    def get(self, request):
        preference = get_object_or_404(UserPreference, user=request.user)
        return self.paginate(request, preference)

    def paginate(self, request, preference):
        query = request.query_params
        ranking = query.get("ranking", "score")
        fields = {
            "score": "score",
            "value": "value_score",
            "performance": "performance_per_million",
            "balanced": "balanced_score",
        }
        if ranking not in fields:
            return Response({"detail": "Invalid ranking."}, status=400)
        profile = learn(
            preference,
            request.user if request.user.is_authenticated else None,
            request.session.get("recommendation_visit"),
        )
        results, picks, weights = report(
            preference,
            available_only=query.get("available_only") == "1",
            sourced_only=query.get("sourced_only") == "1",
            stretch=query.get("stretch") == "1",
            profile=profile,
        )
        if ranking != "score":
            results.sort(key=lambda r: r[fields[ranking]], reverse=True)
        paginator = RecommendationPagination()
        page = paginator.paginate_queryset(results, request, view=self)
        response = paginator.get_paginated_response(
            RecommendationSerializer(page, many=True).data
        )
        response.data["picks"] = (
            {key: RecommendationSerializer(r).data for key, r in picks.items()}
            if paginator.page.number == 1
            else {}
        )
        response.data["learning"] = profile.summary
        response.data["weights"] = weights
        if (
            request.method == "POST"
            and profile.behavior is not None
            and query.get("available_only") == "1"
            and page
            and paginator.page.number == 1
        ):
            log_results(request, results, preference, ranking, len(page))
        if (
            not results
            and query.get("available_only") == "1"
            and query.get("sourced_only") != "1"
        ):
            response.data["sync_running"] = market_refresh_running()
            response.data["empty_hint"] = empty_market_hint(preference)
            if query.get("include_specs") == "1":
                response.data["spec_suggestions"] = SpecSuggestionSerializer(
                    spec_suggestions(preference, profile), many=True
                ).data
        return response


@extend_schema_view(
    post=extend_schema(
        parameters=filters,
        request=UserPreferenceWriteSerializer,
        responses=RecommendationPageSerializer,
    )
)
class PreviewAPIView(RecommendationAPIView):
    permission_classes = []
    http_method_names = ["post", "options"]

    def post(self, request):
        serializer = UserPreferenceWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        preference = UserPreference(**serializer.validated_data)
        return self.paginate(request, preference)


class PrivateAPI(APIView):
    permission_classes = [IsAuthenticated]
    authentication_classes = [JWTAuthentication, SessionAuthentication]


class FeedbackAPI(PrivateAPI):
    @extend_schema(request=FeedbackSerializer, responses=FeedbackSerializer)
    def put(self, request, pk):
        serializer = FeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = get_object_or_404(Smartphone, pk=pk)
        vote = serializer.validated_data["vote"]
        if vote:
            Feedback.objects.update_or_create(
                user=request.user, smartphone=phone, defaults={"vote": vote}
            )
        else:
            Feedback.objects.filter(user=request.user, smartphone=phone).delete()
        Interaction.objects.filter(
            user=request.user, smartphone=phone, kind__in=["like", "dislike"]
        ).delete()
        if vote:
            record(request, "like" if vote > 0 else "dislike", [phone.pk])
        return Response({"vote": vote})


class HistoryAPI(PrivateAPI):
    @extend_schema(responses=SavedSearchSerializer(many=True))
    def get(self, request):
        return Response(
            SavedSearchSerializer(
                SavedSearch.objects.filter(user=request.user)[:20], many=True
            ).data
        )

    @extend_schema(
        request=UserPreferenceWriteSerializer, responses={201: SavedSearchSerializer}
    )
    def post(self, request):
        serializer = UserPreferenceWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        preference = UserPreference(**serializer.validated_data)
        items, _, _ = report(preference, user=request.user, available_only=True)
        # Recompute from trusted data instead of accepting prices from the client.
        results = [
            {
                "id": r["smartphone"].pk,
                "name": r["smartphone"].name,
                "price": r["latest_price"],
                "ram_gb": r["smartphone"].ram_gb,
                "storage_gb": r["smartphone"].storage_gb,
                "score": r["score"],
            }
            for r in items[:5]
        ]
        saved = SavedSearch.objects.create(
            user=request.user,
            preferences=UserPreferenceWriteSerializer(preference).data,
            results=results,
        )
        old = SavedSearch.objects.filter(user=request.user).values("pk")[20:]
        SavedSearch.objects.filter(pk__in=old).delete()
        return Response(SavedSearchSerializer(saved).data, status=201)

    @extend_schema(responses={204: None})
    def delete(self, request):
        SavedSearch.objects.filter(user=request.user).delete()
        return Response(status=204)


class LearningAPI(PrivateAPI):
    @extend_schema(
        request=LearningSettingsSerializer, responses=LearningSettingsSerializer
    )
    @transaction.atomic
    def put(self, request):
        serializer = LearningSettingsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile, _ = LearningProfile.objects.select_for_update().get_or_create(
            user=request.user
        )
        profile.enabled = serializer.validated_data["enabled"]
        if not profile.enabled and profile.collaborative_since:
            invalidate()
        profile.save(update_fields=["enabled"])
        return Response({"enabled": profile.enabled})

    @extend_schema(request=None, responses={204: None})
    @transaction.atomic
    def delete(self, request):
        profile, _ = LearningProfile.objects.select_for_update().get_or_create(
            user=request.user
        )
        if profile.collaborative_since:
            invalidate()
        Interaction.objects.filter(user=request.user).delete()
        profile.reset_at = timezone.now()
        profile.priorities = []
        profile.save(update_fields=["reset_at", "priorities"])
        return Response(status=204)


class BehaviorAPI(PrivateAPI):
    @extend_schema(responses=BehaviorSettingsSerializer)
    def get(self, request):
        profile = (
            LearningProfile.objects.filter(user=request.user).first()
            or LearningProfile()
        )
        count = (
            Interaction.objects.filter(
                user=request.user, created_at__gte=timezone.now() - WINDOW
            )
            .exclude(kind="slate")
            .count()
        )
        return Response(
            {
                "enabled": profile.behavior_enabled,
                "collaborative": bool(profile.collaborative_since),
                "learning": profile.enabled,
                "count": count,
            }
        )

    @extend_schema(
        request=BehaviorSettingsSerializer, responses=BehaviorSettingsSerializer
    )
    @transaction.atomic
    def put(self, request):
        data = BehaviorSettingsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        profile, _ = LearningProfile.objects.select_for_update().get_or_create(
            user=request.user
        )
        profile.behavior_enabled = data.validated_data["enabled"]
        consent = profile.behavior_enabled and data.validated_data.get(
            "collaborative", bool(profile.collaborative_since)
        )
        if consent and not profile.collaborative_since:
            profile.collaborative_since = timezone.now()
        elif not consent and profile.collaborative_since:
            profile.collaborative_since = None
            invalidate()
        profile.save(update_fields=["behavior_enabled", "collaborative_since"])
        if not profile.behavior_enabled:
            Interaction.objects.filter(user=request.user).delete()
        return self.get(request)

    @extend_schema(request=BehaviorInputSerializer, responses={204: None})
    def post(self, request):
        data = BehaviorInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        ids = data.validated_data["ids"]
        if Smartphone.objects.filter(pk__in=ids).count() != len(ids):
            return Response(status=404)
        record(request, data.validated_data["kind"], ids)
        return Response(status=204)

    @extend_schema(request=None, responses={204: None})
    @transaction.atomic
    def delete(self, request):
        profile, _ = LearningProfile.objects.select_for_update().get_or_create(
            user=request.user
        )
        if profile.collaborative_since:
            invalidate()
        Interaction.objects.filter(user=request.user).delete()
        return Response(status=204)
