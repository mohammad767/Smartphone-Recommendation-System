from functools import lru_cache
from drf_spectacular.utils import inline_serializer, OpenApiParameter
from rest_framework import serializers


@lru_cache(maxsize=None)
def wrapped(serializer, many=False):
    name = serializer.__name__.removesuffix("Serializer")
    return inline_serializer(
        name=name + ("List" if many else "") + "Response",
        fields={"data": serializer(many=many)},
    )


available = OpenApiParameter(
    "available_only", int, description="Set to 1 for prices verified within 24 hours."
)
