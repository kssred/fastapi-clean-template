from typing import ClassVar, Optional

from src.core.config import settings
from src.service.cache.backend import CacheBackendABC
from src.service.cache.coder import CacheCoderABC, PickleCoder
from src.service.cache.key_builder import default_key_builder
from src.service.cache.types import KeyBuilder


class CacheService:
    _backend: ClassVar[Optional[CacheBackendABC]] = None
    _prefix: ClassVar[Optional[str]] = None
    _expire: ClassVar[Optional[int]] = None
    _init: ClassVar[bool] = False
    _coder: ClassVar[Optional[type[CacheCoderABC]]] = None
    _key_builder: ClassVar[Optional[KeyBuilder]] = None
    _cache_status_header: ClassVar[Optional[str]] = None
    _enable: ClassVar[bool] = True

    @classmethod
    def init(
        cls,
        backend: CacheBackendABC,
        enable: bool = True,
        prefix: str = "cache",
        expire: Optional[int] = None,
        cache_status_header: str = "X-Cache",
        coder: type[CacheCoderABC] = PickleCoder,
        key_builder: KeyBuilder = default_key_builder,
    ) -> None:
        if cls._init:
            return
        cls._enable = enable
        cls._backend = backend
        cls._prefix = prefix
        cls._expire = expire if expire is not None else settings.CACHE.DEFAULT_EXPIRE
        cls._coder = coder
        cls._key_builder = key_builder
        cls._cache_status_header = cache_status_header
        cls._init = True

    @classmethod
    def reset(cls) -> None:
        cls._init = False
        cls._backend = None
        cls._prefix = None
        cls._expire = None
        cls._coder = None
        cls._key_builder = None
        cls._cache_status_header = None
        cls._enable = True

    @classmethod
    def get_enable(cls) -> bool:
        return cls._enable

    @classmethod
    def get_coder(cls) -> type[CacheCoderABC]:
        assert cls._coder, "Вы должны вызвать init() сначала"
        return cls._coder

    @classmethod
    def get_key_builder(cls) -> KeyBuilder:
        assert cls._key_builder, "Вы должны вызвать init() сначала"
        return cls._key_builder

    @classmethod
    def get_backend(cls) -> CacheBackendABC:
        assert cls._prefix is not None, "Вы должны вызвать init() сначала"
        return cls._backend  # type: ignore

    @classmethod
    def get_prefix(cls):
        return cls._prefix

    @classmethod
    def get_expire(cls):
        return cls._expire

    @classmethod
    def get_cache_status_header(cls):
        assert cls._cache_status_header, "Вы должны вызвать init() сначала"
        return cls._cache_status_header

    @classmethod
    async def clear(
        cls, namespace: Optional[str] = None, key: Optional[str] = None
    ) -> int:
        assert (
            cls._backend and cls._prefix is not None
        ), "Вы должны вызвать init() сначала"
        namespace = cls._prefix + (":" + namespace if namespace else "")
        return await cls._backend.clear(namespace, key)
