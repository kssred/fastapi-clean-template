from functools import lru_cache
from typing import Any

from pydantic import TypeAdapter


@lru_cache(maxsize=256)
def adapter(as_type: Any) -> TypeAdapter[Any]:
    """
    Подготовить сериализатор для записи и чтения JSON

    :param as_type: Тип результата функции или явно заданный тип
    :return: Адаптер для восстановления исходного типа данных
    """

    return TypeAdapter(as_type)
