from collections.abc import Sequence

from src.schemas.base import BASE_SCHEMA
from src.schemas.pagination import PaginationSchema


def get_paginate_schema(
    total_count: int, page_size: int, results: Sequence[BASE_SCHEMA]
) -> PaginationSchema[BASE_SCHEMA]:
    """Превратить результативную схему в Pagination схему"""

    return PaginationSchema(count=total_count, page_size=page_size, results=results)
