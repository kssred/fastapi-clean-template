from abc import abstractmethod
from typing import Any, Optional, TypeVar, Union, overload

T = TypeVar("T", bound=type)


class CacheCoderABC:
    @classmethod
    @abstractmethod
    def encode(cls, value: Any) -> bytes:
        raise NotImplementedError

    @classmethod
    @abstractmethod
    def decode(cls, value: bytes) -> Any:
        raise NotImplementedError

    @overload
    @classmethod
    def decode_as_type(cls, value: bytes, *, value_type: T) -> T: ...

    @overload
    @classmethod
    def decode_as_type(cls, value: bytes, *, value_type: None) -> Any: ...

    @classmethod
    def decode_as_type(cls, value: bytes, *, value_type: Optional[T]) -> Union[T, Any]:
        """Декодирует значение в специфичный тип"""
        raise NotImplementedError
