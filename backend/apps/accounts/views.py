from rest_framework_simplejwt.authentication import JWTAuthentication
from django.contrib.auth import login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.authentication import SessionAuthentication


from drf_spectacular.utils import extend_schema, extend_schema_view
from config.api_docs import wrapped
from drf_spectacular.utils import inline_serializer
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings
from .services.login_guard import OTPThrottle, guarded
from .serializers import (
    RequestOTPSerializer,
    VerifyOTPSerializer,
    UserReadSerializer,
    UserUpdateSerializer,
)

from rest_framework.permissions import IsAuthenticated
from .models import User
from .services.otp import create_otp_session, request_email_otp, verify_otp


from rest_framework_simplejwt.tokens import RefreshToken


class CaptchaResponse(serializers.Serializer):
    detail = serializers.CharField()
    captcha_id = serializers.UUIDField()
    captcha_image = serializers.CharField(
        help_text="Base64 PNG. Valid for one attempt within two minutes."
    )


class OTPLimited(serializers.Serializer):
    detail = serializers.CharField()


def otp_responses(success):
    return {200: success, 403: CaptchaResponse, 429: OTPLimited}


@extend_schema_view(
    post=extend_schema(
        request=RequestOTPSerializer,
        responses=otp_responses(
            inline_serializer(
                "OTPTicket", fields={"temp_token": serializers.UUIDField()}
            )
        ),
    )
)
class RequestOTPAPIView(APIView):
    authentication_classes = []
    throttle_classes = [OTPThrottle]

    def post(self, request):
        serializer = RequestOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data
        return guarded(request, fields, lambda: self.issue(fields))

    def issue(self, fields):
        if "email" in fields:
            otp_data = request_email_otp(fields["email"])
        else:
            if not settings.OTP_SENDER:
                return Response({"detail": "OTP delivery is unavailable."}, status=503)
            user, _ = User.objects.get_or_create(phone=fields["phone"])
            otp_data = create_otp_session(user)
        return Response(
            {"temp_token": otp_data},
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    post=extend_schema(
        request=VerifyOTPSerializer,
        responses=otp_responses(
            inline_serializer(
                "TokenPair",
                fields={
                    "access": serializers.CharField(),
                    "refresh": serializers.CharField(),
                    "user": UserReadSerializer(),
                },
            )
        ),
    )
)
class VerifyOTPAPIView(APIView):
    authentication_classes = []
    throttle_classes = [OTPThrottle]

    def post(self, request):

        serializer = VerifyOTPSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        fields = serializer.validated_data
        return guarded(request, fields, lambda: self.verify(fields))

    def verify(self, fields):
        user = verify_otp(fields["temp_token"], fields["otp"])

        if not user:
            return Response(
                {"error": "Invalid OTP"}, status=status.HTTP_400_BAD_REQUEST
            )

        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
                "user": UserReadSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema_view(
    get=extend_schema(responses=wrapped(UserReadSerializer)),
    patch=extend_schema(
        request=UserUpdateSerializer, responses=wrapped(UserReadSerializer)
    ),
)
class ProfileAPIView(APIView):
    authentication_classes = [JWTAuthentication, SessionAuthentication]

    permission_classes = [IsAuthenticated]

    def get(self, request):

        user = request.user
        serializer = UserReadSerializer(user)
        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    def patch(self, request):
        user = request.user
        serializer = UserUpdateSerializer(user, data=request.data, partial=True)
        if serializer.is_valid():
            user = serializer.save()
            read_serializer = UserReadSerializer(user)
            return Response({"data": read_serializer.data}, status=status.HTTP_200_OK)
        return Response(
            {"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
        )


class SessionData(serializers.Serializer):
    user = UserReadSerializer(allow_null=True)
    csrf = serializers.CharField()


@extend_schema_view(
    get=extend_schema(responses=SessionData),
    post=extend_schema(
        request=VerifyOTPSerializer, responses=otp_responses(SessionData)
    ),
    delete=extend_schema(responses=SessionData),
)
class BrowserSession(APIView):
    """Cookie session for the web client. JWT clients retain their original routes."""

    authentication_classes = [SessionAuthentication]

    def get_throttles(self):
        return [OTPThrottle()] if self.request.method == "POST" else []

    def get(self, request):
        user = request.user
        return Response(
            {
                "user": (
                    UserReadSerializer(user).data if user.is_authenticated else None
                ),
                "csrf": get_token(request),
            }
        )

    @method_decorator(csrf_protect)
    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data
        return guarded(request, fields, lambda: self.verify(request, fields))

    def verify(self, request, fields):
        user = verify_otp(fields["temp_token"], fields["otp"])
        if not user:
            return Response({"detail": "Invalid OTP"}, status=400)
        login(request, user)
        return self.get(request)

    @method_decorator(csrf_protect)
    def delete(self, request):
        logout(request)
        return self.get(request)
