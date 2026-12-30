from typing import Protocol


class CacheBackend(Protocol):
    """Хранилище кеша. При сбоях доступа методы поднимают CacheBackendError"""

    async def version(self, key: str) -> str:
        """Получить текущую версию группы или создать её атомарно"""
        ...

    async def invalidate(self, keys: list[str]) -> None:
        """Одновременно заменить версии указанных групп"""
        ...

    async def get(self, key: str) -> bytes | None:
        """Получить сохранённое значение по ключу"""
        ...

    async def set(
        self, key: str, data: bytes, ttl: int, owner: str | None = None
    ) -> None:
        """
        Атомарно записать данные, снять блокировку и уведомить ожидающих

        Если указан владелец, выполнить все три действия только при совпадении
        с текущим владельцем. При ручной записи снять блокировку без проверки.
        После успешной записи CacheService не вызывает release отдельно.

        :param key: Ключ записи
        :param data: Сериализованные данные
        :param ttl: Время жизни записи в секундах
        :param owner: Идентификатор владельца или None при ручной записи
        """
        ...

    async def delete(self, key: str) -> None:
        """Удалить запись и блокировку, затем уведомить ожидающих"""
        ...

    async def acquire(self, key: str, owner: str, lock_ttl: int) -> bool:
        """Попытаться захватить блокировку на заданное число секунд"""
        ...

    async def wait(self, key: str) -> None:
        """
        Дождаться уведомления или истечения срока блокировки

        После пробуждения вызывающий код повторно проверяет данные и блокировку.
        """
        ...

    async def release(self, key: str, owner: str) -> None:
        """Снять блокировку и уведомить ожидающих, если владелец не сменился"""
        ...

    async def close(self) -> None:
        """Освободить ресурсы хранилища"""
        ...
