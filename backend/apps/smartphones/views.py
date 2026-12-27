from drf_spectacular.utils import extend_schema, extend_schema_view
from config.api_docs import wrapped
from drf_spectacular.utils import OpenApiParameter
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db.models.deletion import ProtectedError
from .models import Brand, Smartphone, PriceHistory
from .catalog import catalog, fresh_offers
from .search import CatalogFilters, search
from .public_cache import public_catalog
from django.db.models import Prefetch
from .serializers import (
    ComparisonSerializer,
    CatalogSerializer,
    BrandSerializer,
    SmartphoneReadSerializer,
    SmartphoneWriteSerializer,
    SmartphoneDetailSerializer,
    PriceHistoryReadSerializer,
    PriceHistoryWriteSerializer,
)


from rest_framework.generics import get_object_or_404

from rest_framework.permissions import IsAdminUser


class CatalogPermission(IsAdminUser):
    def has_permission(self, request, view):
        return request.method in ("GET", "HEAD", "OPTIONS") or super().has_permission(
            request, view
        )


@extend_schema_view(
    get=extend_schema(
        operation_id="brands_list", responses=wrapped(BrandSerializer, True)
    ),
    post=extend_schema(
        request=BrandSerializer, responses={201: wrapped(BrandSerializer)}
    ),
)
class BrandAPIView(APIView):
    def get(self, request):
        brands = Brand.objects.all().order_by("id")
        serializer = BrandSerializer(brands, many=True)

        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    permission_classes = [CatalogPermission]

    def post(self, request):
        serializer = BrandSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response({"data": serializer.data}, status=status.HTTP_201_CREATED)

        return Response(
            {"message": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
        )


@extend_schema_view(
    get=extend_schema(responses=wrapped(BrandSerializer)),
    patch=extend_schema(request=BrandSerializer, responses=wrapped(BrandSerializer)),
    delete=extend_schema(responses={204: None}),
)
class BrandDetailAPIView(APIView):

    def get(self, request, pk):
        brand = get_object_or_404(Brand, pk=pk)
        serializer = BrandSerializer(brand)
        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    permission_classes = [CatalogPermission]

    def patch(self, request, pk):
        brand = get_object_or_404(Brand, pk=pk)
        serializer = BrandSerializer(brand, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({"data": serializer.data}, status=status.HTTP_200_OK)

        return Response(
            {"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
        )

    def delete(self, request, pk):
        brand = get_object_or_404(Brand, pk=pk)
        try:
            brand.delete()
        except ProtectedError:
            return Response({"detail": "Brand is in use."}, status=409)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema_view(
    get=extend_schema(
        operation_id="smartphones_list",
        parameters=[CatalogFilters],
        responses=wrapped(CatalogSerializer, True),
    ),
    post=extend_schema(
        request=SmartphoneWriteSerializer,
        responses={201: wrapped(SmartphoneReadSerializer)},
    ),
)
class SmartphoneAPIView(APIView):
    def get_authenticators(self):
        from rest_framework.authentication import SessionAuthentication

        authenticators = super().get_authenticators()
        if getattr(getattr(self, "request", None), "method", None) in ("GET", "HEAD"):
            authenticators.append(SessionAuthentication())
        return authenticators

    def get(self, request):
        params = CatalogFilters(data=request.query_params)
        params.is_valid(raise_exception=True)
        filters = params.validated_data
        if filters["sort"] == "personal":
            if not request.user.is_authenticated:
                return Response({"detail": "Login required."}, status=401)
            return Response(
                {
                    "data": CatalogSerializer(
                        search(filters, request.user), many=True
                    ).data
                },
                headers={"Cache-Control": "private, no-store"},
            )
        return public_catalog(
            filters,
            lambda: {"data": CatalogSerializer(search(filters), many=True).data},
        )

    permission_classes = [CatalogPermission]

    def post(self, request):
        serializer = SmartphoneWriteSerializer(data=request.data)
        if serializer.is_valid():
            phone = serializer.save()

            read_serializer = SmartphoneReadSerializer(phone)
            return Response(
                {"data": read_serializer.data}, status=status.HTTP_201_CREATED
            )
        return Response({"errors": serializer.errors}, status.HTTP_400_BAD_REQUEST)


@extend_schema_view(
    get=extend_schema(responses=wrapped(SmartphoneDetailSerializer)),
    patch=extend_schema(
        request=SmartphoneWriteSerializer, responses=wrapped(SmartphoneReadSerializer)
    ),
    delete=extend_schema(responses={204: None}),
)
class SmartphoneDetailAPIView(APIView):
    def get(self, request, pk):
        phone = get_object_or_404(
            catalog().prefetch_related(
                "price_history", Prefetch("variants__offers", queryset=fresh_offers())
            ),
            pk=pk,
        )

        serializer = SmartphoneDetailSerializer(phone)
        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    permission_classes = [CatalogPermission]

    def patch(self, request, pk):
        phone = get_object_or_404(Smartphone, pk=pk)
        serializer = SmartphoneWriteSerializer(phone, data=request.data, partial=True)
        if serializer.is_valid():
            phone = serializer.save()

            read_serializer = SmartphoneReadSerializer(phone)
            return Response({"data": read_serializer.data}, status=status.HTTP_200_OK)

        return Response({"errors": serializer.errors}, status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        phone = get_object_or_404(Smartphone, pk=pk)
        phone.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema_view(
    get=extend_schema(responses=wrapped(PriceHistoryReadSerializer, True)),
    post=extend_schema(
        request={
            "application/json": {
                "type": "object",
                "required": ["price"],
                "properties": {"price": {"type": "integer", "minimum": 1}},
            }
        },
        responses={201: wrapped(PriceHistoryReadSerializer)},
    ),
)
class PriceHistoryAPIView(APIView):
    def get(self, request, pk):
        get_object_or_404(Smartphone, pk=pk)
        prices = PriceHistory.objects.filter(smartphone_id=pk).order_by(
            "-created_at", "-pk"
        )
        serializer = PriceHistoryReadSerializer(prices, many=True)
        return Response({"data": serializer.data}, status=status.HTTP_200_OK)

    permission_classes = [CatalogPermission]

    def post(self, request, pk):
        data = request.data.copy()
        smartphone = get_object_or_404(Smartphone, pk=pk)
        data["smartphone"] = smartphone.id

        serializer = PriceHistoryWriteSerializer(data=data)
        if serializer.is_valid():
            price = serializer.save()

            read_serializer = PriceHistoryReadSerializer(price)

            return Response(
                {"data": read_serializer.data}, status=status.HTTP_201_CREATED
            )

        return Response(
            {"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST
        )


@extend_schema_view(delete=extend_schema(responses={204: None}))
class PriceHistoryDetailAPIView(APIView):
    permission_classes = [CatalogPermission]

    def delete(self, request, pk):

        price = get_object_or_404(PriceHistory, pk=pk)

        price.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema_view(
    get=extend_schema(
        parameters=[
            OpenApiParameter(
                "ids", str, required=True, description="Comma-separated IDs, e.g. 1,2"
            )
        ],
        responses=wrapped(ComparisonSerializer, True),
    )
)
class ComparePhones(APIView):
    def get(self, request):
        """Compare two to four different phones in the requested order."""
        ids = request.query_params.get("ids", "").split(",")
        if not 2 <= len(ids) <= 4 or any(
            not value.isascii() or not value.isdigit() or len(value) > 18
            for value in ids
        ):
            return Response({"detail": "Use ids=1,2 with two to four IDs."}, status=400)
        ids = list(map(int, ids))
        if len(set(ids)) != len(ids) or min(ids) < 1:
            return Response({"detail": "Choose distinct positive IDs."}, status=400)
        from django.db.models import OuterRef, Subquery

        primary = fresh_offers().filter(
            variant__smartphone=OuterRef("pk"),
            variant__ram_gb=OuterRef("ram_gb"),
            variant__storage_gb=OuterRef("storage_gb"),
        )
        phones = (
            catalog()
            .annotate(primary_offer=Subquery(primary.values("price")[:1]))
            .in_bulk(ids)
        )
        if len(phones) != len(ids):
            return Response({"detail": "Phone not found."}, status=404)
        return Response(
            {"data": ComparisonSerializer([phones[pk] for pk in ids], many=True).data}
        )
