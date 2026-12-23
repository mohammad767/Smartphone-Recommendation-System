from django.urls import path
from .views import CalculateScore, RecommendationAPIView, PreviewAPIView


urlpatterns = [
    path("preview/", PreviewAPIView.as_view()),
    path("calc-score/", CalculateScore.as_view()),
    path("", RecommendationAPIView.as_view()),
]
