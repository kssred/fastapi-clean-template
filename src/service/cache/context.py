from contextvars import ContextVar
from enum import StrEnum


class CacheMode(StrEnum):
    DEFAULT = "default"
    REFRESH = "refresh"
    BYPASS = "bypass"


cache_mode_var = ContextVar("cache_mode", default=CacheMode.DEFAULT)
