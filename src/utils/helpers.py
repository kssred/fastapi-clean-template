import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from functools import wraps
from typing import Any

type RetryFilter = Callable[[Exception], bool]


def async_retry(
    delays: Sequence[float] = (5, 10),
    *,
    raise_exception: bool = True,
    retry_if: RetryFilter | None = None,
) -> Any:
    """
    Повторить выполнение асинхронной функции при ошибке

    :param delays: Паузы в секундах перед каждым повтором. Первый вызов выполняется сразу
    :param raise_exception: Пробросить последнюю ошибку или вернуть None
    :param retry_if: Проверка ошибки перед повтором. По умолчанию повторять при любом Exception
    """

    # После последней попытки повторов нет.
    retry_delays = (*delays, None)

    def wrapper[**P, T](func: Callable[P, Awaitable[T]]):
        """Обернуть функцию с сохранением её имени и сигнатуры."""

        @wraps(func)
        async def inner_wrapper(*args: P.args, **kwargs: P.kwargs) -> T | None:
            """Выполнить функцию с заданным количеством попыток."""
            for delay in retry_delays:
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    if delay is None or (retry_if is not None and not retry_if(e)):
                        if raise_exception:
                            raise
                        return None
                if delay:
                    await asyncio.sleep(delay)

            return None

        return inner_wrapper

    return wrapper


def sync_retry(
    delays: Sequence[float] = (5, 10),
    *,
    raise_exception: bool = True,
    retry_if: RetryFilter | None = None,
) -> Any:
    """
    Повторить выполнение синхронной функции при ошибке

    :param delays: Паузы в секундах перед каждым повтором. Первый вызов выполняется сразу
    :param raise_exception: Пробросить последнюю ошибку или вернуть None
    :param retry_if: Проверка ошибки перед повтором. По умолчанию повторять при любом Exception
    """

    # После последней попытки повторов нет.
    retry_delays = (*delays, None)

    def wrapper[**P, T](func: Callable[P, T]):
        """Обернуть функцию с сохранением её имени и сигнатуры."""

        @wraps(func)
        def inner_wrapper(*args: P.args, **kwargs: P.kwargs) -> T | None:
            """Выполнить функцию с заданным количеством попыток."""
            for delay in retry_delays:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if delay is None or (retry_if is not None and not retry_if(e)):
                        if raise_exception:
                            raise
                        return None
                if delay:
                    time.sleep(delay)

            return None

        return inner_wrapper

    return wrapper
