import hashlib
from collections.abc import Callable
from typing import Any

from starlette.requests import Request
from starlette.responses import Response


def default_key_builder(
    func: Callable[..., Any],
    namespace: str = "",
    *,
    request: Request | None = None,
    response: Response | None = None,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> str:
    args, kwargs = _clear_instances(args, kwargs)
    cache_key = hashlib.md5(
        f"{func.__module__}:{func.__name__}:{args}:{kwargs}".encode()
    ).hexdigest()

    if not namespace:
        return cache_key
    else:
        return f"{namespace}:{cache_key}"


def _clear_instances(
    args: tuple[Any, ...], kwargs: dict[str, Any]
) -> tuple[tuple[Any, ...], dict[str, Any]]:
    def serialize_instance(obj: Any) -> str:
        """
        Преобразует объект в строку, подходящую для использования в ключе кеша.
        Учитывает класс и ключевые атрибуты объекта.
        """
        if hasattr(obj, "__dict__"):
            return f"{obj.__class__.__name__}"
        elif hasattr(obj, "__repr__"):
            return repr(obj)
        elif hasattr(obj, "__str__"):
            return str(obj)
        else:
            return f"{obj.__class__.__name__}:{id(obj)}"

    # Преобразуем аргументы
    cleared_args = [
        serialize_instance(arg) if hasattr(arg, "__class__") else arg for arg in args
    ]

    # Преобразуем ключевые аргументы
    cleared_kwargs = {
        kwarg: serialize_instance(value) if hasattr(value, "__class__") else value
        for kwarg, value in kwargs.items()
    }

    return tuple(cleared_args), cleared_kwargs
