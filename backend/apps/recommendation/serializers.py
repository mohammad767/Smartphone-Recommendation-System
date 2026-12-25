from rest_framework import serializers
from apps.smartphones.serializers import SmartphoneReadSerializer


class RecommendationSerializer(serializers.Serializer):
    smartphone = SmartphoneReadSerializer()
    latest_price = serializers.IntegerField()
    source_url = serializers.CharField(allow_blank=True)
    priced_at = serializers.DateTimeField()
    recommendation_score = serializers.FloatField(source="score")
    value_score = serializers.FloatField()
    performance_per_million = serializers.FloatField()
    breakdown = serializers.DictField()


class RecommendationPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = RecommendationSerializer(many=True)
