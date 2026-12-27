from django.urls import path
from . import market, advice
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
    path("variants/<int:pk>/advice/", advice.VariantAdvice.as_view()),
    path("smartphones/budget-picks/", advice.BudgetPicks.as_view()),
    path("variants/<int:pk>/history/", market.PriceSeries.as_view()),
    path("smartphones/<int:pk>/similar/", market.SimilarPhones.as_view()),
    path("favorites/", market.Favorites.as_view()),
    path("favorites/<int:pk>/", market.FavoriteToggle.as_view()),
    path("alerts/", market.Alerts.as_view()),
    path("alerts/<int:pk>/", market.AlertDetail.as_view()),
    path("smartphones/compare/", ComparePhones.as_view()),
    path("brands/", BrandAPIView.as_view()),
    path("brands/<int:pk>/", BrandDetailAPIView.as_view()),
    path("smartphones/", SmartphoneAPIView.as_view()),
    path("smartphones/<int:pk>/", SmartphoneDetailAPIView.as_view()),
    path("smartphones/<int:pk>/prices/", PriceHistoryAPIView.as_view()),
    path("prices/<int:pk>/", PriceHistoryDetailAPIView.as_view()),
]
