
"""Views for the reviews API."""

from typing import Any

from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.pagination import StandardResultsSetPagination
from apps.users.decorators import rate_limit

from .models import Review
from .permissions import IsReviewOwnerOrAdminOrReadOnly
from .serializers import ReviewReadSerializer, ReviewWriteSerializer
from .tasks import send_review_notification


class ReviewViewSet(viewsets.ModelViewSet):
    """API endpoint for managing reviews."""

    def perform_create(self, serializer: serializers.BaseSerializer) -> None:
        """Save a review and notify the doctor after commit."""
        review = serializer.save()

        transaction.on_commit(
            lambda: send_review_notification.delay(review.pk)
    )
    queryset = Review.objects.select_related(
        "appointment",
        "appointment__doctor",
    )
    permission_classes = [
        IsAuthenticatedOrReadOnly,
        IsReviewOwnerOrAdminOrReadOnly,
    ]
    pagination_class = StandardResultsSetPagination
    filterset_fields = {
        "appointment__doctor": ["exact"],
        "rating": ["exact", "gte", "lte"],
    }
    ordering_fields = ["rating", "created_at"]
    search_fields = ["comment"]

    @rate_limit(scope="user", requests=5, period="minute")
    def create(
        self,
        request: Request,
        *args: Any,
        **kwargs: Any,
    ) -> Response:
        """Create a review with a Redis rate limit."""
        return super().create(request, *args, **kwargs)

    def get_serializer_class(self) -> type[serializers.BaseSerializer]:
        """Return a serializer depending on the request action."""
        if self.action in ["list", "retrieve"]:
            return ReviewReadSerializer
        return ReviewWriteSerializer
