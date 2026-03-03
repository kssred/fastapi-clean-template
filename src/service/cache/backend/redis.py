from typing import Optional

from redis.asyncio import Redis

from src.core.config import settings
from src.service.cache.backend import CacheBackendABC


class RedisBackend(CacheBackendABC):
    def __init__(self, redis_client: Optional[Redis] = None) -> None:
        if not redis_client:
            redis_client = Redis(
                host=settings.REDIS.HOST,
                port=settings.REDIS.PORT,
                db=settings.REDIS.CACHE_DB,
            )

        self.redis = redis_client

    async def get_with_ttl(self, key: str) -> tuple[int, Optional[bytes]]:
        async with self.redis.pipeline() as pipe:
            return await pipe.ttl(key).get(key).execute()  # type: ignore[union-attr,no-any-return]

    async def get(self, key: str) -> Optional[bytes]:
        return await self.redis.get(key)

    async def set(
        self, key: str, value: bytes, expire: Optional[int] = None
    ) -> Optional[bytes]:
        return await self.redis.set(key, value, expire)

    async def clear(
        self, namespace: Optional[str] = None, key: Optional[str] = None
    ) -> int:
        if namespace and key is None:
            keys = await self.redis.keys(f"{namespace}:*")
            if keys:
                await self.redis.delete(*keys)
                return len(keys)
        elif key and namespace:
            return await self.redis.delete(f"{namespace}:{key}")
        elif key:
            return await self.redis.delete(key)

        return 0
