from typing import Any, Literal, NotRequired, TypedDict

from sqlalchemy import ColumnElement, Select, asc, desc
from sqlalchemy.orm import DeclarativeBase, InstrumentedAttribute

from .exceptions import BadSortFormat

SORT_ASCENDING = "asc"
SORT_DESCENDING = "desc"


class SortDict(TypedDict):
    model: type[DeclarativeBase] | None
    field: NotRequired[str]
    function: NotRequired[ColumnElement[Any]]
    direction: Literal["asc", "desc"]
    nulls: Literal["last", "first"] | None


class Sort:
    def __init__(self, sort_spec: SortDict):
        self.sort_spec = sort_spec

        field_name = sort_spec.get("field", None)
        function = sort_spec.get("function", None)
        if (field_name is None and function is None) or (
            field_name is not None and function is not None
        ):
            raise BadSortFormat("Необходимо указать либо `field` либо `function`")

        try:
            direction = sort_spec["direction"]
        except KeyError:
            raise BadSortFormat("`field` и `direction` обязательные атрибуты") from None

        if direction not in [SORT_ASCENDING, SORT_DESCENDING]:
            raise BadSortFormat(f"Направление {direction} не валидное")

        self.model = sort_spec.get("model")
        self.field_name = field_name
        self.function = function
        self.direction = direction
        self.nulls = sort_spec.get("nulls", "last")

    def get_named_models(self):
        if "model" in self.sort_spec:
            return {self.sort_spec["model"]}
        return set()

    def format_for_sqlalchemy(self, query: Select):
        direction = self.direction

        if self.field_name:
            field_name = self.field_name
            if self.model:
                field: str | InstrumentedAttribute | ColumnElement[Any] = getattr(
                    self.model, field_name
                )
            else:
                field = field_name
        else:
            field = self.function  # type: ignore

        sort_fnc = desc(field) if direction == SORT_DESCENDING else asc(field)

        if self.nulls == "last":
            return sort_fnc.nullslast()
        elif self.nulls == "first":
            return sort_fnc.nullsfirst()
        else:
            return sort_fnc


def get_named_models(sorts):
    models = set()
    for sort in sorts:
        models.update(sort.get_named_models())
    return models


def apply_sorts[QT: tuple](query: Select[QT], sort_spec: list[SortDict]) -> Select[QT]:
    """
    Применить сортировку

    :param query: Запрос через SQLAlchemy
    :param load_spec: Данные для загрузки полей

        ```
        load_spec = [
            SortDict(model=SmthModel, field="name", direction="asc", nulls="last")
        ]
        ```
    :return: Запрос с применённой сортировкой
    """

    sorts = [Sort(item) for item in sort_spec]

    sqlalchemy_sorts = [sort.format_for_sqlalchemy(query) for sort in sorts]

    if sqlalchemy_sorts:
        query = query.order_by(*sqlalchemy_sorts)  # type: ignore

    return query
