from django.urls import path
from .views import (
    ComparePhones,
    BrandAPIView,
    BrandDetailAPIView,
    SmartphoneAPIView,
    SmartphoneDetailAPIView,
    PriceHistoryAPIView,
    PriceHistoryDetailAPIView,
)

urlpatterns = [
    path("smartphones/compare/", ComparePhones.as_view()),
    path("brands/", BrandAPIView.as_view()),
    path("brands/<int:pk>/", BrandDetailAPIView.as_view()),
    path("smartphones/", SmartphoneAPIView.as_view()),
    path("smartphones/<int:pk>/", SmartphoneDetailAPIView.as_view()),
    path("smartphones/<int:pk>/prices/", PriceHistoryAPIView.as_view()),
    path("prices/<int:pk>/", PriceHistoryDetailAPIView.as_view()),
]
