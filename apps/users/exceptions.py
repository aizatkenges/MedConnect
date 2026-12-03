"""Exceptions of the users app."""

from django.utils.translation import gettext_lazy
from rest_framework.exceptions import APIException
from rest_framework.status import HTTP_400_BAD_REQUEST


class BusinessRuleError(APIException):
    """Raised when a business rule of the clinic is violated."""

    status_code = HTTP_400_BAD_REQUEST
    default_detail = gettext_lazy("Business rule was violated.")
    default_code = "business_rule_error"
