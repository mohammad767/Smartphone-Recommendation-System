from rest_framework import serializers
from .models import SavedSearch
from apps.smartphones.serializers import SmartphoneReadSerializer


class SpecPhoneSerializer(SmartphoneReadSerializer):
    class Meta(SmartphoneReadSerializer.Meta):
        fields = [f for f in SmartphoneReadSerializer.Meta.fields if f != "price_check"]


class SpecSuggestionSerializer(serializers.Serializer):
    smartphone = SpecPhoneSerializer()
    recommendation_score = serializers.FloatField(source="score")
    reasons = serializers.ListField(child=serializers.CharField())
    caveats = serializers.ListField(child=serializers.CharField())


class RecommendationSerializer(serializers.Serializer):
    smartphone = SmartphoneReadSerializer()
    latest_price = serializers.IntegerField()
    source_url = serializers.CharField(allow_blank=True)
    priced_at = serializers.DateTimeField()
    recommendation_score = serializers.FloatField(source="score")
    value_score = serializers.FloatField()
    performance_per_million = serializers.FloatField()
    breakdown = serializers.DictField()
    value_index = serializers.FloatField()
    balanced_score = serializers.FloatField()
    coverage = serializers.IntegerField()
    feedback = serializers.IntegerField()
    reasons = serializers.ListField(child=serializers.CharField())
    caveats = serializers.ListField(child=serializers.CharField())


class LearningSettingsSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


class LearningSummarySerializer(LearningSettingsSerializer):
    base = serializers.DictField(child=serializers.FloatField())
    preferences = serializers.IntegerField()
    searches = serializers.IntegerField()
    votes = serializers.IntegerField()
    favorites = serializers.IntegerField()


class EmptyMarketHintSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(
        choices=["budget", "no_fresh_prices", "empty_catalog"]
    )
    lowest_price = serializers.IntegerField(allow_null=True)


class RecommendationPageSerializer(serializers.Serializer):
    empty_hint = EmptyMarketHintSerializer(required=False)
    sync_running = serializers.BooleanField(required=False)
    spec_suggestions = SpecSuggestionSerializer(many=True, required=False)
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = RecommendationSerializer(many=True)

    learning = LearningSummarySerializer()
    weights = serializers.DictField(child=serializers.FloatField())
    picks = serializers.DictField(child=RecommendationSerializer())


class FeedbackSerializer(serializers.Serializer):
    vote = serializers.ChoiceField(choices=[-1, 0, 1])


class SavedSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedSearch
        fields = ["id", "created_at", "preferences", "results"]
