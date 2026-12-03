from django.core.cache import cache

from .models import MedicationCategory
from .serializers import MedicationCategorySerializer


class ActiveMedicationCategoriesCacheAccessor:
    """Stores active medication categories in the cache."""

    CACHE_KEY = "prescriptions:active-medication-categories"
    TIMEOUT = 60 * 5  # 5 MINUTES

    @classmethod
    def get(cls) -> list:
        """Return active categories from cache or database."""
        categories_data = cache.get(cls.CACHE_KEY)

        if categories_data is None:
            categories = MedicationCategory.objects.filter(
                is_active=True,
            )
            serializer = MedicationCategorySerializer(
                categories,
                many=True,
            )

            categories_data = list(serializer.data)

            cache.set(
                cls.CACHE_KEY,
                categories_data,
                timeout=cls.TIMEOUT,
            )
        return categories_data

    @classmethod
    def delete(cls) -> None:
        """Remove active categories from the cache."""
        cache.delete(cls.CACHE_KEY)
