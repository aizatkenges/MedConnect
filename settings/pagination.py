from rest_framework.pagination import PageNumberPagination

DEFAULT_PAGE_SIZE = 10


class MedConnectPagination(PageNumberPagination):
    """Paginate API lists with the project's default page size."""

    page_size = DEFAULT_PAGE_SIZE
