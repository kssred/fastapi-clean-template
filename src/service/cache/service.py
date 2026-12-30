import asyncio
from collections.abc import Awaitable, Callable, Generator, Sequence
from contextlib import contextmanager
from logging import getLogger
from typing import Any
from uuid import uuid4

from src.core.config import settings
from src.core.config.base import CacheSettings

from . import decorator
from .backend import CacheBackend
from .context import CacheMode, cache_mode_var
from .exceptions import CacheBackendError
from .keys import digest
from .serializer import adapter
from .singleflight import SingleFlight

logger = getLogger(__name__)
MISSING = object()


class CacheService:
    def __init__(
        self, backend: CacheBackend, config: CacheSettings = settings.CACHE
    ) -> None:
        """Подключить хранилище и настроить объединение одновременных запросов"""

        self.backend = backend
        self.config = config

        self._flight = SingleFlight()

    def cached(
        self,
        group: str,
        *,
        ttl: int | None = None,
        exclude: Sequence[str] = (),
        respect_no_cache: bool = True,
    ):
        """
        Кешировать результат асинхронной функции

        :param group: Группа для совместной инвалидации
        :param ttl: Время жизни в секундах
        :param exclude: Имена аргументов, не влияющих на результат
        :param respect_no_cache: Учитывать принудительное обновление кеша
        :return: Декоратор с сохранением сигнатуры функции
        """

        return decorator.cached(self, group, self._ttl(ttl), exclude, respect_no_cache)

    async def get(
        self, group: str, key: str, *, as_type: Any = Any, default: Any = None
    ) -> Any:
        """
        Получить значение из текущей версии группы

        :param group: Группа кеша
        :param key: Ключ записи
        :param as_type: Тип для восстановления значения из JSON
        :param default: Результат при отсутствии записи
        """

        if self.bypassed or cache_mode_var.get() == CacheMode.REFRESH:
            return default

        try:
            value = await self._read(await self._key(group, key), as_type)
            return default if value is MISSING else value
        except CacheBackendError:
            logger.warning("Ошибка чтения кеша группы %s", group, exc_info=True)
            return default

    async def set(
        self, group: str, key: str, value: Any, *, ttl: int | None = None
    ) -> None:
        """Сохранить значение в группе на заданное число секунд"""

        if self.bypassed:
            return

        expire = self._ttl(ttl)
        try:
            entry = await self._key(group, key)
            await self._write(entry, value, expire, Any)
            self._flight.forget(entry)
        except CacheBackendError:
            logger.warning("Ошибка получения версии группы %s", group, exc_info=True)

    async def get_or_set[T](
        self,
        group: str,
        key: str,
        loader: Callable[[], Awaitable[T]],
        *,
        as_type: Any = Any,
        ttl: int | None = None,
        respect_no_cache: bool = True,
    ) -> T:
        """
        Получить значение или вычислить его под распределённой блокировкой

        :param group: Группа кеша
        :param key: Ключ записи
        :param loader: Асинхронная функция без аргументов
        :param as_type: Тип для сериализации и восстановления результата
        :param ttl: Время жизни в секундах
        :param respect_no_cache: Пропускать чтение при обновлении кеша
        :return: Сохранённое или заново вычисленное значение
        """

        if self.bypassed:
            return await loader()

        expire = self._ttl(ttl)
        refresh = respect_no_cache and cache_mode_var.get() == CacheMode.REFRESH
        try:
            entry = await self._key(group, key)
        except CacheBackendError:
            logger.warning("Ошибка доступа к версии группы %s", group, exc_info=True)

            return await self._flight.run(
                f"offline:{group}:{digest(key)}", refresh, loader
            )

        return await self._flight.run(
            entry, refresh, lambda: self._load(entry, loader, as_type, expire, refresh)
        )

    async def _load[T](
        self,
        entry: str,
        loader: Callable[[], Awaitable[T]],
        as_type: Any,
        expire: int,
        refresh: bool,
    ) -> T:
        """Получить результат другого процесса или вычислить его под блокировкой"""

        acquired = False
        owner = uuid4().hex
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.config.LOCK_WAIT_TIMEOUT

        try:
            while True:
                if not refresh:
                    value = await self._read(entry, as_type)
                    if value is not MISSING:
                        return value

                acquired = await self.backend.acquire(
                    entry, owner, self.config.LOCK_TIMEOUT
                )

                if acquired or loop.time() >= deadline:
                    break

                try:
                    async with asyncio.timeout_at(deadline):
                        await self.backend.wait(entry)
                except TimeoutError:
                    # Последняя проверка на случай потери уведомления.
                    continue

        except CacheBackendError:
            logger.warning("Ошибка доступа к кешу %s", entry, exc_info=True)
            return await loader()

        if not acquired:
            return await loader()

        written = False
        try:
            if not refresh:
                try:
                    value = await self._read(entry, as_type)
                except CacheBackendError:
                    logger.warning("Ошибка чтения кеша %s", entry, exc_info=True)
                else:
                    if value is not MISSING:
                        return value

            result = await loader()
            written = await self._write(entry, result, expire, as_type, owner)
            return result

        finally:
            if not written:
                try:
                    await self.backend.release(entry, owner)
                except CacheBackendError:
                    logger.warning(
                        "Ошибка освобождения блокировки %s", entry, exc_info=True
                    )

    async def delete(self, group: str, key: str) -> None:
        """Удалить отдельную запись независимо от режима HTTP-запроса"""

        if not self.config.ENABLED:
            return

        try:
            entry = await self._key(group, key)
            await self.backend.delete(entry)
            self._flight.forget(entry)
        except CacheBackendError:
            logger.error("Ошибка удаления записи группы %s", group, exc_info=True)

    async def invalidate(self, *groups: str) -> None:
        """Обновить версии групп после успешного изменения исходных данных"""

        if not self.config.ENABLED or not groups:
            return

        try:
            await self.backend.invalidate(
                [self._version_key(group) for group in groups]
            )
        except CacheBackendError:
            logger.error("Ошибка инвалидации групп %s", groups, exc_info=True)

    async def close(self) -> None:
        """Закрыть соединения с хранилищем при завершении процесса"""

        await self.backend.close()

    def _ttl(self, ttl: int | None) -> int:
        """Проверить срок хранения или выбрать значение по умолчанию"""

        if ttl is None:
            return self.config.DEFAULT_EXPIRE

        if not isinstance(ttl, int) or ttl <= 0:
            raise ValueError("TTL должен быть целым положительным числом секунд")

        return int(ttl)

    def _version_key(self, group: str) -> str:
        """Сформировать ключ версии группы"""

        if not group:
            raise ValueError("Не задана группа кеша")

        return f"{self.config.PREFIX}:version:{group}"

    async def _key(self, group: str, key: str) -> str:
        """Зафиксировать версию группы до начала вычисления результата"""

        version = await self.backend.version(self._version_key(group))

        return f"{self.config.PREFIX}:data:{group}:{version}:{digest(key)}"

    async def _read(self, key: str, as_type: Any) -> Any:
        """Восстановить значение из JSON, отличая отсутствие записи от None"""

        data = await self.backend.get(key)

        if data is not None:
            try:
                return adapter(as_type).validate_json(data, strict=True)
            except Exception:
                logger.warning("Не удалось восстановить значение кеша %s", key)

        return MISSING

    async def _write(
        self, key: str, value: Any, ttl: int, as_type: Any, owner: str | None = None
    ) -> bool:
        """Сохранить результат, не прерывая запрос при ошибке кеширования"""

        try:
            data = adapter(as_type).dump_json(value, round_trip=True, warnings="error")
        except Exception:
            logger.warning("Не удалось сериализовать значение кеша %s", key)
            return False

        try:
            await self.backend.set(key, data, ttl, owner)
            return True
        except CacheBackendError:
            logger.warning("Не удалось записать значение кеша %s", key, exc_info=True)
            return False

    @property
    def bypassed(self) -> bool:
        """Проверить, отключено ли кеширование в текущем контексте"""

        return not self.config.ENABLED or cache_mode_var.get() == CacheMode.BYPASS

    @contextmanager
    def refresh(self) -> Generator[None]:
        """Обновлять значения без чтения кеша, сохраняя приоритет no-store"""

        with cache_mode_var.set(
            CacheMode.BYPASS if self.bypassed else CacheMode.REFRESH
        ):
            yield

    @contextmanager
    def bypass(self) -> Generator[None]:
        """Временно отключить чтение и запись результатов"""

        with cache_mode_var.set(CacheMode.BYPASS):
            yield
