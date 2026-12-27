from django.db import transaction
from apps.recommendation.learning import remember, priorities
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, extend_schema_view
from config.api_docs import wrapped
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .models import UserPreference
from .serializers import UserPreferenceReadSerializer, UserPreferenceWriteSerializer
from rest_framework.generics import get_object_or_404

from rest_framework.permissions import IsAuthenticated


@extend_schema_view(
    get=extend_schema(responses=wrapped(UserPreferenceReadSerializer)),
    post=extend_schema(
        request=UserPreferenceWriteSerializer,
        responses=wrapped(UserPreferenceReadSerializer),
    ),
    patch=extend_schema(
        request=UserPreferenceWriteSerializer,
        responses=wrapped(UserPreferenceReadSerializer),
    ),
)
class UserPreferenceAPIView(APIView):
    authentication_classes = [JWTAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        preference = get_object_or_404(
            UserPreference.objects.select_related("preferred_brand"), user=request.user
        )
        serializer = UserPreferenceReadSerializer(preference)
        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    @transaction.atomic
    def post(self, request):
        user = request.user
        serializer = UserPreferenceWriteSerializer(data=request.data)
        if serializer.is_valid():
            preference, created = UserPreference.objects.get_or_create(
                user=user, defaults=serializer.validated_data
            )
            if not created:
                return Response(
                    {"errors": "Preferences already exist. Use PATCH."}, status=409
                )
            remember(preference)
            read_serializer = UserPreferenceReadSerializer(preference)
            return Response({"data": read_serializer.data}, status=status.HTTP_200_OK)
        return Response(
            {"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
        )

    @transaction.atomic
    def patch(self, request):
        preference = get_object_or_404(
            UserPreference.objects.select_for_update(), user=request.user
        )
        serializer = UserPreferenceWriteSerializer(
            preference, data=request.data, partial=True
        )
        if serializer.is_valid():
            before = priorities(preference)
            preference = serializer.save()
            if priorities(preference) != before:
                remember(preference)
            read_serializer = UserPreferenceReadSerializer(preference)
            return Response({"data": read_serializer.data}, status=status.HTTP_200_OK)
        return Response(
            {"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
        )
