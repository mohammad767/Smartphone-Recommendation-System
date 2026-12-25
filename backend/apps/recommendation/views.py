from drf_spectacular.utils import extend_schema, extend_schema_view
from config.api_docs import available
from drf_spectacular.utils import OpenApiParameter
from .serializers import RecommendationPageSerializer
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.pagination import PageNumberPagination

from apps.smartphones.models import Smartphone
from .serializers import RecommendationSerializer
from .engine import get_recommendations, rank_phones
from apps.users.models import UserPreference
from apps.users.serializers import UserPreferenceWriteSerializer
from .scoring import calculate_and_save_scores_bulk


filters = [
    available,
    OpenApiParameter("ranking", str, enum=["score", "value", "performance"]),
    OpenApiParameter("sourced_only", int),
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

    def get(self, request):
        recommendations = get_recommendations(
            request.user,
            available_only=request.query_params.get("available_only") == "1",
        )

        return self.paginate(request, recommendations)

    def paginate(self, request, recommendations):
        if request.query_params.get("sourced_only") == "1":
            recommendations = [item for item in recommendations if item["source_url"]]
        ranking = request.query_params.get("ranking", "score")
        if ranking not in ("score", "value", "performance"):
            return Response({"detail": "Invalid ranking."}, status=400)
        if ranking != "score":
            field = "value_score" if ranking == "value" else "performance_per_million"
            recommendations.sort(key=lambda item: item[field], reverse=True)
        paginator = RecommendationPagination()
        page = paginator.paginate_queryset(recommendations, request, view=self)
        serializer = RecommendationSerializer(page, many=True)

        return paginator.get_paginated_response(serializer.data)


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
        return self.paginate(
            request,
            rank_phones(
                preference,
                available_only=request.query_params.get("available_only") == "1",
            ),
        )
