from collections.abc import (
    AsyncGenerator,
    AsyncIterator,
    Callable,
    Coroutine,
    Generator,
)
from typing import (
    Any,
    ParamSpec,
    TypedDict,
    TypeVar,
)

PARAM = ParamSpec("PARAM")
RETURN_TYPE = TypeVar("RETURN_TYPE")


class EmptyDict(TypedDict):
    """Пустой словарь для использования в аннотациях"""


OpenAPIResponseType = dict[int | str, dict[str, Any]]
DependencyCallable = Callable[
    ...,
    RETURN_TYPE
    | Coroutine[None, None, RETURN_TYPE]
    | AsyncGenerator[RETURN_TYPE]
    | Generator[RETURN_TYPE]
    | AsyncIterator[RETURN_TYPE],
]
