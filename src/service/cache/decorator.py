from collections.abc import Awaitable, Callable, Coroutine, Sequence
from functools import wraps
from inspect import iscoroutinefunction, signature
from typing import TYPE_CHECKING, Any, get_type_hints

from .keys import function_key

if TYPE_CHECKING:
    from .service import CacheService


def cached[**P, T](
    service: CacheService,
    group: str,
    ttl: int | None,
    exclude: Sequence[str],
    respect_no_cache: bool,
) -> Callable[[Callable[P, Awaitable[T]]], Callable[P, Coroutine[Any, Any, T]]]:
    """Подготовить декоратор для заданной группы кеша"""

    def decorate(
        func: Callable[P, Awaitable[T]],
    ) -> Callable[P, Coroutine[Any, Any, T]]:
        """Проверить параметры функции и сохранить её сигнатуру"""

        if not iscoroutinefunction(func):
            raise TypeError("Кеширование поддерживается только для async def")

        sig = signature(func)
        name = f"{func.__module__}.{func.__qualname__}"
        ignored = frozenset(exclude)
        if unknown := ignored.difference(sig.parameters):
            raise ValueError(f"{name}, неизвестные аргументы exclude {sorted(unknown)}")

        if sig.return_annotation is sig.empty:
            raise TypeError(f"Для {name} необходима аннотация результата")

        result_type = get_type_hints(func, include_extras=True)["return"]

        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            """Получить результат из кеша или выполнить исходную функцию"""

            if service.bypassed:
                return await func(*args, **kwargs)

            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            arguments = {k: v for k, v in bound.arguments.items() if k not in ignored}

            return await service.get_or_set(
                group=group,
                key=function_key(name, arguments),
                loader=lambda: func(*args, **kwargs),
                as_type=result_type,
                ttl=ttl,
                respect_no_cache=respect_no_cache,
            )

        return wrapper

    return decorate
