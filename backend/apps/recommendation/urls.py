from django.urls import path
from .views import (
    LearningAPI,
    BehaviorAPI,
    FeedbackAPI,
    HistoryAPI,
    CalculateScore,
    RecommendationAPIView,
    PreviewAPIView,
)


urlpatterns = [
    path("behavior/", BehaviorAPI.as_view()),
    path("learning/", LearningAPI.as_view()),
    path("feedback/<int:pk>/", FeedbackAPI.as_view()),
    path("history/", HistoryAPI.as_view()),
    path("preview/", PreviewAPIView.as_view()),
    path("calc-score/", CalculateScore.as_view()),
    path("", RecommendationAPIView.as_view()),
]
