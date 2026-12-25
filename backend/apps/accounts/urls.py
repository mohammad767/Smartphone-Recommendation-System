from django.urls import path
from .views import (
    RequestOTPAPIView,
    VerifyOTPAPIView,
    ProfileAPIView,
    BrowserSession,
)

from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.views import TokenRefreshView


class RefreshThrottle(AnonRateThrottle):
    scope = "refresh"
    rate = "30/min"


class ThrottledRefresh(TokenRefreshView):
    throttle_classes = [RefreshThrottle]


urlpatterns = [
    path("session/", BrowserSession.as_view()),
    path("request-otp/", RequestOTPAPIView.as_view()),
    path("verify-otp/", VerifyOTPAPIView.as_view()),
    path("profile/", ProfileAPIView.as_view()),
    path("token/refresh/", ThrottledRefresh.as_view()),
]
