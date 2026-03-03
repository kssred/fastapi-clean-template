import asyncio
from functools import partial
from typing import Callable, ParamSpec, TypeVar

import anyio.to_thread

_loop = None

P = ParamSpec("P")
T = TypeVar("T")


def run_async(coro):
    global _loop

    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)

    return _loop.run_until_complete(coro)


async def run_in_threadpool(
    func: Callable[P, T], *args: P.args, **kwargs: P.kwargs
) -> T:
    """Запустить синхронную функцию асинхронно в отдельном потоке"""

    if kwargs:
        func = partial(func, **kwargs)

    return await anyio.to_thread.run_sync(func, *args)
