from collections.abc import Iterable
from typing import Any, NamedTuple, TypeVar

from pydantic import TypeAdapter, ValidationError
from redis import RedisError, WatchError
from redis.asyncio import Redis
from redis.maint_notifications import MaintNotificationsConfig

from src.core.config import settings
from src.utils.repository import KeyValueRepositoryABC
from src.utils.repository.exceptions import NoResultFound, RepositoryException

T = TypeVar("T", bound=NamedTuple)


def _create_client() -> Redis:
    """Создать клиент Redis для данных приложения"""

    return Redis(
        host=settings.REDIS.HOST,
        port=settings.REDIS.PORT,
        db=settings.REDIS.DATA_DB,
        maint_notifications_config=MaintNotificationsConfig(enabled=False),
    )


class RedisRepository(KeyValueRepositoryABC[T]):
    base_key: str
    model: type[T]

    def __init__(self, client: Redis | None = None) -> None:
        """Подключить общий клиент или создать собственный пул Redis"""

        self.redis = client if client is not None else _create_client()

        self._owns_client = client is None
        self._adapter = TypeAdapter(self.model)

    async def get(self, key: str) -> T:
        """Получить запись по ключу"""

        try:
            return self._decode(await self.redis.get(f"{self.base_key}:{key}"))
        except RedisError as exc:
            raise RepositoryException from exc

    async def exists(self, key: str) -> bool:
        """Проверить наличие ключа без загрузки данных"""

        try:
            return bool(await self.redis.exists(f"{self.base_key}:{key}"))
        except RedisError as exc:
            raise RepositoryException from exc

    async def filter(self, key_pattern: str) -> list[dict[str, T]]:
        """Прочитать записи порциями, пропуская истёкшие во время обхода ключи"""

        result: dict[str, T] = {}
        cursor = 0
        try:
            while True:
                cursor, keys = await self.redis.scan(
                    cursor, match=f"{self.base_key}:{key_pattern}", count=100
                )
                if keys:
                    values = await self.redis.mget(keys)
                    for key, value in zip(keys, values, strict=True):
                        if value is not None:
                            name = key.decode() if isinstance(key, bytes) else key
                            result[name] = self._decode(value)
                if not cursor:
                    break
        except RedisError as exc:
            raise RepositoryException from exc

        if not result:
            raise NoResultFound

        return [{key: value} for key, value in result.items()]

    async def create(self, key: str, data: T, **kwargs) -> T:
        """Сохранить модель в JSON с необязательным сроком хранения"""

        try:
            await self.redis.set(
                f"{self.base_key}:{key}",
                self._adapter.dump_json(data, warnings="error"),
                ex=kwargs.get("ex"),
            )
        except RedisError as exc:
            raise RepositoryException from exc

        return data

    async def update(
        self, key: str, data: dict[str, Any], fields: Iterable[str], **kwargs
    ) -> T:
        """Обновить поля без потери параллельных изменений и существующего TTL"""

        name = f"{self.base_key}:{key}"
        changes = {field: data[field] for field in fields}
        ex = kwargs.get("ex")

        try:
            async with self.redis.pipeline() as pipe:
                for _ in range(5):
                    try:
                        await pipe.watch(name)
                        current = self._decode(await pipe.get(name))
                        updated = self._adapter.validate_python(
                            current._asdict() | changes
                        )
                        pipe.multi()
                        pipe.set(
                            name,
                            self._adapter.dump_json(updated, warnings="error"),
                            ex=ex,
                            keepttl=ex is None,
                        )
                        await pipe.execute()
                        return updated
                    except WatchError:
                        continue
        except RedisError as exc:
            raise RepositoryException from exc

        raise RepositoryException("Запись Redis изменилась во время обновления")

    async def delete(self, key: str, **kwargs) -> None:
        """Удалить запись по ключу"""

        try:
            await self.redis.delete(f"{self.base_key}:{key}")
        except RedisError as exc:
            raise RepositoryException from exc

    async def close(self) -> None:
        """Закрыть только собственный пул подключений"""

        if self._owns_client:
            await self.redis.aclose()

    @classmethod
    async def check_connection(cls) -> None:
        """Проверить доступность Redis и закрыть временный клиент"""

        async with _create_client() as redis:
            await redis.ping()

    def _decode(self, value: bytes | str | None) -> T:
        """Восстановить типизированную запись из JSON"""

        if value is None:
            raise NoResultFound
        try:
            return self._adapter.validate_json(value)
        except ValidationError as exc:
            raise RepositoryException("Некорректные данные в Redis") from exc
