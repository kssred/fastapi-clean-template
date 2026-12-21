from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from fastapi import Request, Response


class KeyBuilder(Protocol):
    def __call__(
        self,
        __function: Callable[..., Any],
        __namespace: str = ...,
        /,
        *,
        request: Request | None = ...,
        response: Response | None = ...,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> Awaitable[str] | str: ...
