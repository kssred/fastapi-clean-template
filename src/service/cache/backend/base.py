from abc import ABC, abstractmethod


class CacheBackendABC(ABC):
    @abstractmethod
    async def get_with_ttl(self, key: str) -> tuple[int, bytes | None]:
        raise NotImplementedError

    @abstractmethod
    async def get(self, key: str) -> bytes | None:
        raise NotImplementedError

    @abstractmethod
    async def set(
        self, key: str, value: bytes, expire: int | None = None
    ) -> bytes | None:
        raise NotImplementedError

    @abstractmethod
    async def clear(self, namespace: str | None = None, key: str | None = None) -> int:
        raise NotImplementedError
