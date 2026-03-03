from typing import Any, Awaitable, Callable, Optional, Protocol, Union

from fastapi import Request, Response


class KeyBuilder(Protocol):
    def __call__(
        self,
        __function: Callable[..., Any],
        __namespace: str = ...,
        *,
        request: Optional[Request] = ...,
        response: Optional[Response] = ...,
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> Union[Awaitable[str], str]: ...
