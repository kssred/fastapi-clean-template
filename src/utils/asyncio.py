from collections.abc import Callable
from functools import partial

import anyio.to_thread


async def run_in_threadpool[**P, T](
    func: Callable[P, T], *args: P.args, **kwargs: P.kwargs
) -> T:
    """Запустить синхронную функцию асинхронно в отдельном потоке"""

    if kwargs:
        func = partial(func, **kwargs)

    return await anyio.to_thread.run_sync(func, *args)  # type: ignore
