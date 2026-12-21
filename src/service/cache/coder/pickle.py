import pickle
from typing import Any

from src.service.cache.coder.base import CacheCoderABC, T


class PickleCoder(CacheCoderABC):
    @classmethod
    def encode(cls, value: Any) -> bytes:
        return pickle.dumps(value)

    @classmethod
    def decode(cls, value: bytes) -> Any:
        return pickle.loads(value)

    @classmethod
    def decode_as_type(cls, value: bytes, *, value_type: T | None) -> T | Any:
        """Декодирует значение в специфичный тип"""
        return cls.decode(value)
