import json
from datetime import date, time
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Any
from uuid import UUID

from pydantic import BaseModel


def _normalize(value: Any) -> Any:
    """
    Привести аргумент к однозначному представлению с учётом типа

    :param value: Значение аргумента или часть вложенной структуры
    :raises TypeError: Тип значения не поддерживается
    """

    cls = type(value)
    name = f"{cls.__module__}.{cls.__qualname__}"

    if isinstance(value, Enum):
        return [name, value.name]

    if value is None or cls in (bool, int, str):
        return value

    if isinstance(value, float):
        return [name, value.hex()]

    if isinstance(value, (UUID, Decimal)):
        return [name, str(value)]

    if isinstance(value, (date, time)):
        return [name, value.isoformat(), getattr(value, "fold", 0)]

    if isinstance(value, BaseModel):
        return [name, _normalize(dict(value))]

    if isinstance(value, dict):
        pairs = [(_normalize(k), _normalize(v)) for k, v in value.items()]
        return [name, sorted(pairs, key=json.dumps)]

    if isinstance(value, (set, frozenset)):
        return [name, sorted(map(_normalize, value), key=json.dumps)]

    if isinstance(value, (list, tuple)):
        return [name, list(map(_normalize, value))]

    raise TypeError(f"Неподдерживаемый тип аргумента кеша {name}")


def function_key(name: str, arguments: dict[str, Any]) -> str:
    """
    Сформировать ключ по имени функции и её аргументам

    :param name: Полное имя функции
    :param arguments: Аргументы с учётом значений по умолчанию
    :return: Стабильное представление вызова для хеширования
    """

    normalized = {}
    for key, value in arguments.items():
        try:
            normalized[key] = _normalize(value)
        except TypeError as exc:
            raise TypeError(f"{name}, аргумент {key!r}. {exc}") from exc

    return json.dumps([name, normalized], separators=(",", ":"), sort_keys=True)


def digest(key: str) -> str:
    """Скрыть аргументы функции и ручные ключи в именах записей Redis"""

    return sha256(key.encode()).hexdigest()
