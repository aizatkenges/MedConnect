"""Views for the reviews API."""

from typing import Any

from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED

from apps.common.pagination import StandardResultsSetPagination
from apps.users.decorators import rate_limit

from .models import Review
from .permissions import IsReviewOwnerOrAdminOrReadOnly
from .serializers import ReviewReadSerializer, ReviewWriteSerializer
from .tasks import send_review_notification

READ_ACTIONS = ("list", "retrieve")


class ReviewViewSet(viewsets.ModelViewSet):
    """CRUD for reviews of completed appointments."""

    queryset = Review.objects.select_related(
        "appointment__patient",
        "appointment__doctor__user",
        "appointment__doctor__specialization",
    ).order_by("-created_at", "pk")
    permission_classes = (IsReviewOwnerOrAdminOrReadOnly,)
    pagination_class = StandardResultsSetPagination
    filterset_fields = {
        "appointment__doctor": ["exact"],
        "rating": ["exact", "gte", "lte"],
    }
    ordering_fields = ("rating", "created_at")
    search_fields = ("comment",)

    def get_serializer_class(self) -> type[serializers.BaseSerializer]:
        """Return the read serializer for reading, else the write one."""
        if self.action in READ_ACTIONS:
            return ReviewReadSerializer
        return ReviewWriteSerializer

    def _read_response(self, review: Review, status_code: int) -> Response:
        """Answer a write request with the review in the read format."""
        serializer = ReviewReadSerializer(
            review, context=self.get_serializer_context()
        )
        return Response(serializer.data, status=status_code)

    @rate_limit(scope="user", requests=5, period="minute")
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Create a review (5 a minute) and notify the doctor."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return self._read_response(serializer.instance, HTTP_201_CREATED)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Change a review and return it in the read format."""
        partial = kwargs.pop("partial", False)
        serializer = self.get_serializer(
            self.get_object(), data=request.data, partial=partial
        )
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return self._read_response(serializer.instance, HTTP_200_OK)

    def perform_create(self, serializer: serializers.BaseSerializer) -> None:
        """Save the review and queue the e-mail after the commit."""
        review = serializer.save()
        transaction.on_commit(
            lambda: send_review_notification.delay(review.pk)
        )
