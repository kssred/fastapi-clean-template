from .factory import get_cache_backend
from .service import CacheService

cache = CacheService(get_cache_backend())

__all__ = ["CacheService", "cache"]
