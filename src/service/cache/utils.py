from inspect import Parameter, Signature
from typing import Optional

from fastapi import Request

from src.service.cache.service import CacheService


def locate_param(
    signature: Signature, dep_param: Parameter, to_inject: list[Parameter]
) -> Parameter:
    """Находит параметр в декорированном endpoint"""

    param = next(
        (
            p
            for p in signature.parameters.values()
            if p.annotation is dep_param.annotation
        ),
        None,  # pyright: ignore [reportArgumentType]
    )

    if param is None:
        to_inject.append(dep_param)
        param = dep_param

    return param


def is_request_uncacheable(request: Optional[Request]) -> bool:
    """Проверяет должен ли кешироваться запрос"""

    if not CacheService.get_enable():
        return True

    if request is None:
        return False
    if request.method != "GET":
        return False
    return request.headers.get("Cache-Control") in ("no-store", "no-cache")
