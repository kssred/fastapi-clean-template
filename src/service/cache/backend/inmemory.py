import asyncio
from collections import OrderedDict
from contextlib import suppress
from contextvars import Context
from dataclasses import dataclass, field
from heapq import heapify, heappop, heappush
from time import monotonic
from uuid import uuid4

from src.core.config import settings


@dataclass(slots=True)
class CacheEntry:
    """Сериализованное значение и срок его хранения"""

    data: bytes
    expires_at: float


@dataclass(slots=True)
class CacheLock:
    """Владелец блокировки и событие для ожидающих корутин"""

    owner: str
    expires_at: float
    released: asyncio.Event = field(default_factory=asyncio.Event)


class InMemoryBackend:
    """Локальный кеш для корутин одного цикла событий"""

    def __init__(
        self,
        max_size: int = settings.CACHE.MEMORY_MAX_SIZE,
        cleanup_interval: float = settings.CACHE.CLEANUP_INTERVAL,
    ) -> None:
        """
        Подготовить локальное хранилище без запуска фоновых задач

        :param max_size: Максимальное количество записей с данными
        :param cleanup_interval: Интервал очистки в секундах
        :raises ValueError: Лимит записей или интервал неположительный
        """

        if max_size <= 0 or cleanup_interval <= 0:
            raise ValueError(
                "Лимит записей и интервал очистки должны быть положительными"
            )

        self._max_size = max_size
        self._cleanup_interval = cleanup_interval
        self._cleanup_task: asyncio.Task[None] | None = None

        self._storage: OrderedDict[str, CacheEntry] = OrderedDict()
        self._expirations: list[tuple[float, str]] = []
        self._versions: dict[str, str] = {}
        self._locks: dict[str, CacheLock] = {}

    async def version(self, key: str) -> str:
        """Получить версию группы или создать её при первом обращении"""

        if key not in self._versions:
            self._versions[key] = uuid4().hex

        return self._versions[key]

    async def invalidate(self, keys: list[str]) -> None:
        """Сменить версии групп без перебора закешированных значений"""

        for key in keys:
            self._versions[key] = uuid4().hex

    async def get(self, key: str) -> bytes | None:
        """Получить актуальное значение и отметить его последним использованным"""

        entry = self._storage.get(key)
        if entry is None:
            return None

        if entry.expires_at <= monotonic():
            del self._storage[key]
            return None

        self._storage.move_to_end(key)
        return entry.data

    async def set(
        self, key: str, data: bytes, ttl: int, owner: str | None = None
    ) -> None:
        """
        Записать значение, освободить блокировку и разбудить ожидающих

        :param key: Ключ записи
        :param data: Сериализованные данные
        :param ttl: Время жизни в секундах
        :param owner: Владелец блокировки или None при ручной записи
        """

        if owner is not None:
            lock = self._active_lock(key)
            if lock is None or lock.owner != owner:
                return

        now = monotonic()
        self._storage[key] = CacheEntry(data, now + ttl)
        self._storage.move_to_end(key)

        heappush(self._expirations, (now + ttl, key))
        self._expire_entries(now)

        if len(self._storage) > self._max_size:
            self._storage.popitem(last=False)

        self._release_lock(key)
        self._ensure_cleanup()

    async def delete(self, key: str) -> None:
        """Удалить значение и запретить старому владельцу восстановить его"""

        self._storage.pop(key, None)
        self._release_lock(key)

    async def acquire(self, key: str, owner: str, lock_ttl: int) -> bool:
        """
        Захватить свободную или истёкшую блокировку

        :param key: Ключ записи
        :param owner: Идентификатор владельца
        :param lock_ttl: Срок блокировки в секундах
        :return: Удалось ли захватить блокировку
        """

        if self._active_lock(key) is not None:
            return False

        self._locks[key] = CacheLock(owner, monotonic() + lock_ttl)
        self._ensure_cleanup()
        return True

    async def wait(self, key: str) -> None:
        """Дождаться освобождения блокировки или окончания её срока"""

        lock = self._active_lock(key)
        if lock is None:
            return

        with suppress(TimeoutError):
            async with asyncio.timeout(lock.expires_at - monotonic()):
                await lock.released.wait()

    async def release(self, key: str, owner: str) -> None:
        """Освободить блокировку только от имени её владельца"""

        lock = self._locks.get(key)
        if lock is not None and lock.owner == owner:
            self._release_lock(key)

    async def close(self) -> None:
        """Остановить очистку, разбудить ожидающих и удалить локальные данные"""

        task = self._cleanup_task
        self._cleanup_task = None

        self._storage.clear()
        self._expirations.clear()
        self._versions.clear()

        for lock in self._locks.values():
            lock.released.set()
        self._locks.clear()

        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    def _expire_entries(self, now: float) -> None:
        """
        Удалить просроченные значения в порядке истечения TTL

        :param now: Текущее значение монотонных часов
        """

        while self._expirations and self._expirations[0][0] <= now:
            expires_at, key = heappop(self._expirations)
            entry = self._storage.get(key)
            if entry is not None and entry.expires_at == expires_at:
                del self._storage[key]

        # Обновление, удаление и LRU оставляют в очереди старые сроки
        if not self._storage:
            self._expirations.clear()

        elif len(self._expirations) > 2 * len(self._storage):
            self._expirations = [
                (entry.expires_at, key) for key, entry in self._storage.items()
            ]
            heapify(self._expirations)

    def _active_lock(self, key: str) -> CacheLock | None:
        """Получить действующую блокировку и удалить истёкшую"""

        lock = self._locks.get(key)
        if lock is not None and lock.expires_at <= monotonic():
            self._release_lock(key)
            return None

        return lock

    def _release_lock(self, key: str) -> None:
        """Снять блокировку и уведомить все ожидающие корутины"""

        lock = self._locks.pop(key, None)
        if lock is not None:
            lock.released.set()

    def _ensure_cleanup(self) -> None:
        """Запустить одну задачу очистки без контекста HTTP-запроса"""

        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup(), context=Context())

    async def _cleanup(self) -> None:
        """Периодически удалять истёкшие записи и блокировки, пока хранилище занято"""

        while self._storage or self._locks:
            await asyncio.sleep(self._cleanup_interval)

            now = monotonic()

            self._expire_entries(now)

            for key, lock in list(self._locks.items()):
                if lock.expires_at <= now:
                    self._release_lock(key)
