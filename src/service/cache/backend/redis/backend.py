from collections.abc import Callable
from functools import wraps
from types import CoroutineType
from typing import Any, cast
from uuid import uuid4

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.maint_notifications import MaintNotificationsConfig

from src.core.config import settings
from src.service.cache.exceptions import CacheBackendError

from .scripts import GET_OR_CREATE_VERSION, RELEASE_LOCK, SET_AND_RELEASE_LOCK
from .subscriber import RedisLockSubscriber


def _translate_redis_errors[**P, T](
    method: Callable[P, CoroutineType[Any, Any, T]],
) -> Callable[P, CoroutineType[Any, Any, T]]:
    """Преобразовать ошибки Redis в ошибки хранилища кеша"""

    @wraps(method)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        """Сохранить исходное исключение для диагностики"""

        try:
            return await method(*args, **kwargs)
        except RedisError as exc:
            raise CacheBackendError from exc

    return wrapper


class RedisBackend:
    def __init__(
        self, client: Redis | None = None, *, prefix: str = settings.CACHE.PREFIX
    ) -> None:
        """
        Подготовить клиент Redis и подписчика без открытия соединений

        :param client: Клиент Redis или None для создания по настройкам проекта
        :param prefix: Префикс канала, совпадающий с префиксом ключей кеша
        """

        self.client = (
            client
            if client is not None
            else Redis.from_url(
                settings.REDIS.URL,
                db=settings.REDIS.CACHE_DB,
                maint_notifications_config=MaintNotificationsConfig(enabled=False),
                socket_connect_timeout=1,
                socket_timeout=1,
                retry=Retry(NoBackoff(), 0),
            )
        )

        db = self.client.connection_pool.connection_kwargs.get("db", 0)
        self._release_channel = f"{prefix}:{settings.ENV_STATE}:{db}:released"
        self._subscriber = RedisLockSubscriber(self.client, self._release_channel)

    @_translate_redis_errors
    async def version(self, key: str) -> str:
        """Получить версию группы, создав новую при отсутствии ключа"""

        version = await self.client.eval(GET_OR_CREATE_VERSION, 1, key, uuid4().hex)
        return cast(bytes, version).decode()

    @_translate_redis_errors
    async def invalidate(self, keys: list[str]) -> None:
        """Заменить версии групп одной командой без перебора записей"""

        await self.client.mset({key: uuid4().hex for key in keys})

    @_translate_redis_errors
    async def get(self, key: str) -> bytes | None:
        """Получить JSON по ключу или None при отсутствии записи"""

        return cast(bytes | None, await self.client.get(key))

    @_translate_redis_errors
    async def set(
        self, key: str, data: bytes, ttl: int, owner: str | None = None
    ) -> None:
        """
        Записать значение, исключив запись после потери блокировки

        :param key: Ключ записи
        :param data: Сериализованные данные
        :param ttl: Время жизни в секундах
        :param owner: Идентификатор владельца при пересчёте значения
        """

        if owner is None:
            async with self.client.pipeline() as pipe:
                pipe.set(key, data, ex=ttl)
                pipe.delete(f"{key}:lock")
                pipe.publish(self._release_channel, key)
                await pipe.execute()
        else:
            await self.client.eval(
                SET_AND_RELEASE_LOCK,
                2,
                key,
                f"{key}:lock",
                owner,
                data,
                ttl,
                self._release_channel,
            )

    @_translate_redis_errors
    async def delete(self, key: str) -> None:
        """Удалить запись и запретить её восстановление текущим владельцем"""

        async with self.client.pipeline() as pipe:
            pipe.delete(key, f"{key}:lock")
            pipe.publish(self._release_channel, key)
            await pipe.execute()

    @_translate_redis_errors
    async def acquire(self, key: str, owner: str, lock_ttl: int) -> bool:
        """Захватить свободную блокировку на ограниченное время"""

        return bool(
            await self.client.set(f"{key}:lock", owner, nx=True, px=lock_ttl * 1000)
        )

    @_translate_redis_errors
    async def wait(self, key: str) -> None:
        """Дождаться смены состояния блокировки через Redis Pub/Sub"""

        await self._subscriber.wait_for_release(key)

    @_translate_redis_errors
    async def release(self, key: str, owner: str) -> None:
        """Снять блокировку только от имени её владельца"""

        await self.client.eval(
            RELEASE_LOCK, 2, f"{key}:lock", key, owner, self._release_channel
        )

    @_translate_redis_errors
    async def close(self) -> None:
        """Остановить подписчика и закрыть пул соединений Redis"""

        await self._subscriber.close()
        await self.client.aclose()
