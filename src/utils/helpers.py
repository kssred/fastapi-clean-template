import asyncio
import time
from collections.abc import Callable
from functools import wraps
from typing import Any

from src.exceptions import ProjectException


class RetryException(ProjectException):
    reason = "Ошибка при повторном запуске функции"


class NoResult:
    pass


def async_retry(retry: int = 3, raise_exception: bool = True) -> Any:
    """
    Декоратор для повторения выполнения асинхронной функции

    :param retry: Количество попыток
    :param raise_exception: Вызывать ли ошибку при истечении количества попыток
    """

    def wrapper(func):
        async def inner_wrapper(*args, **kwargs):
            count_retry = 1

            exception = RetryException()
            result = NoResult

            while count_retry <= retry:
                if count_retry == 2:
                    await asyncio.sleep(5)
                elif count_retry == 3:
                    await asyncio.sleep(10)
                elif count_retry != 1:
                    await asyncio.sleep(15)

                try:
                    result = await func(*args, **kwargs)
                    break
                except Exception as e:
                    count_retry += 1
                    exception = e

            if result != NoResult:
                return result

            if raise_exception:
                raise exception
            else:
                return None

        return inner_wrapper

    return wrapper


def sync_retry(retry: int = 3, raise_exception: bool = True) -> Any:
    """
    Декоратор для повторения выполнения синхронной функции

    :param retry: Количество попыток
    :param raise_exception: Вызывать ли ошибку при истечении количества попыток
    """

    def wrapper(func: Callable):
        @wraps(func)
        def inner_wrapper(*args, **kwargs):
            count_retry = 1

            exception = RetryException()
            result = NoResult

            while count_retry <= retry:
                if count_retry == 2:
                    time.sleep(5)
                elif count_retry == 3:
                    time.sleep(10)
                elif count_retry != 1:
                    time.sleep(15)

                try:
                    result = func(*args, **kwargs)
                    break
                except Exception as e:
                    count_retry += 1
                    exception = e

            if result != NoResult:
                return result

            if raise_exception:
                raise exception
            return None

        return inner_wrapper

    return wrapper
