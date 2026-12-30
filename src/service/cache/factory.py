from src.core.config import settings
from src.core.config.base import CacheSettings

from .backend import CacheBackend, InMemoryBackend, RedisBackend, SQLiteBackend


def get_cache_backend(config: CacheSettings = settings.CACHE) -> CacheBackend:
    """
    Создать выбранное хранилище кеша

    :param config: Настройки кеширования
    :return: Хранилище для CacheService
    """

    match config.BACKEND:
        case "redis":
            return RedisBackend(prefix=config.PREFIX)
        case "inmemory":
            return InMemoryBackend(
                max_size=config.MEMORY_MAX_SIZE,
                cleanup_interval=config.CLEANUP_INTERVAL,
            )
        case "sqlite":
            return SQLiteBackend(
                path=config.SQLITE_PATH,
                max_size=config.SQLITE_MAX_SIZE,
                busy_timeout=config.SQLITE_BUSY_TIMEOUT,
                cleanup_interval=config.CLEANUP_INTERVAL,
            )
        case _:
            raise ValueError(f"Неизвестный backend кеша '{config.BACKEND}'")
