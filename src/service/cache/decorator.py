from functools import wraps
from inspect import Parameter, Signature, isawaitable, iscoroutinefunction
from logging import getLogger
from typing import Awaitable, Callable, Optional, ParamSpec, TypeVar, Union, cast

from fastapi import Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.dependencies.utils import get_typed_return_annotation, get_typed_signature

from src.service.cache.coder import CacheCoderABC
from src.service.cache.service import CacheService
from src.service.cache.types import KeyBuilder
from src.service.cache.utils import is_request_uncacheable, locate_param
from src.utils.enums import SecondsTo

PARAM = ParamSpec("PARAM")
RETURN_TYPE = TypeVar("RETURN_TYPE")

logger = getLogger(__name__)


def _augment_signature(signature: Signature, *extra: Parameter) -> Signature:
    if not extra:
        return signature

    parameters = list(signature.parameters.values())
    variadic_keyword_params: list[Parameter] = []
    while parameters and parameters[-1].kind is Parameter.VAR_KEYWORD:
        variadic_keyword_params.append(parameters.pop())

    return signature.replace(parameters=[*parameters, *extra, *variadic_keyword_params])


# Её нормально/адекватно не уменьшить из-за типизации
def cache(
    expire: Optional[Union[int, SecondsTo, Callable]] = None,
    coder: Optional[type[CacheCoderABC]] = None,
    key_builder: Optional[KeyBuilder] = None,
    namespace: str = "",
    injected_dependency_namespace: str = "__cache",
) -> Callable[
    [Callable[PARAM, Awaitable[RETURN_TYPE]]],
    Callable[PARAM, Awaitable[Union[RETURN_TYPE, Response]]],
]:
    injected_request = Parameter(
        name=f"{injected_dependency_namespace}_request",
        annotation=Request,
        kind=Parameter.KEYWORD_ONLY,
    )
    injected_response = Parameter(
        name=f"{injected_dependency_namespace}_response",
        annotation=Response,
        kind=Parameter.KEYWORD_ONLY,
    )

    def wrapper(
        func: Callable[PARAM, Awaitable[RETURN_TYPE]],
    ) -> Callable[PARAM, Awaitable[Union[RETURN_TYPE, Response]]]:
        wrapped_signature = get_typed_signature(func)
        to_inject: list[Parameter] = []
        request_param = locate_param(wrapped_signature, injected_request, to_inject)
        response_param = locate_param(wrapped_signature, injected_response, to_inject)
        return_type = get_typed_return_annotation(func)

        @wraps(func)
        async def inner(
            *args: PARAM.args, **kwargs: PARAM.kwargs
        ) -> Union[RETURN_TYPE, Response]:
            nonlocal expire
            nonlocal coder
            nonlocal key_builder

            async def ensure_async_func(
                *args: PARAM.args, **kwargs: PARAM.kwargs
            ) -> RETURN_TYPE:
                kwargs.pop(injected_request.name, None)
                kwargs.pop(injected_response.name, None)

                if iscoroutinefunction(func):
                    return await func(*args, **kwargs)
                else:
                    return await run_in_threadpool(func, *args, **kwargs)  # type: ignore[arg-type]

            copy_kwargs = kwargs.copy()
            request: Optional[Request] = copy_kwargs.pop(request_param.name, None)  # type: ignore[assignment]
            response: Optional[Response] = copy_kwargs.pop(response_param.name, None)  # type: ignore[assignment]

            if is_request_uncacheable(request):
                return await ensure_async_func(*args, **kwargs)

            prefix = CacheService.get_prefix()
            coder = coder or CacheService.get_coder()
            if expire and callable(expire):
                expire_value = expire()
            else:
                expire_value = expire or CacheService.get_expire()
            key_builder = key_builder or CacheService.get_key_builder()
            backend = CacheService.get_backend()
            cache_status_header = CacheService.get_cache_status_header()

            cache_key = key_builder(
                func,
                f"{prefix}:{namespace}",
                request=request,
                response=response,
                args=args,
                kwargs=copy_kwargs,
            )
            if isawaitable(cache_key):
                cache_key = await cache_key
            assert isinstance(cache_key, str)

            try:
                ttl, cached = await backend.get_with_ttl(cache_key)
            except Exception:
                logger.warning(
                    f"Ошибка при получении ключа '{cache_key}' от бэкенда",
                    exc_info=True,
                )
                ttl, cached = 0, None

            if cached is None:
                result = await ensure_async_func(*args, **kwargs)
                to_cache = coder.encode(result)

                try:
                    await backend.set(cache_key, to_cache, expire_value)
                except Exception:
                    logger.warning(
                        f"Ошибка при установке кеш-ключа '{cache_key}' в бэкенде:",
                        exc_info=True,
                    )

                if response:
                    response.headers.update(
                        {
                            "Cache-Control": f"max-age={expire_value}",
                            "ETag": f"W/{hash(to_cache)}",
                            cache_status_header: "MISS",
                        }
                    )

            else:
                if response:
                    etag = f"W/{hash(cached)}"
                    response.headers.update(
                        {
                            "Cache-Control": f"max-age={ttl}",
                            "ETag": etag,
                            cache_status_header: "HIT",
                        }
                    )

                    if_none_match = request and request.headers.get("if-none-match")
                    if if_none_match == etag:
                        response.status_code = status.HTTP_304_NOT_MODIFIED
                        return response

                result = cast(
                    RETURN_TYPE, coder.decode_as_type(cached, value_type=return_type)
                )

            return result

        inner.__signature__ = _augment_signature(wrapped_signature, *to_inject)  # type: ignore[attr-defined]

        return inner

    return wrapper
