# type: ignore

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Select, TextClause, and_, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import IntegrityError as IntegrityErrorSA
from sqlalchemy.exc import MultipleResultsFound as MultipleResultsFoundSA
from sqlalchemy.exc import NoResultFound as NoResultFoundSA
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import BASE_MODEL_co, async_session_maker
from src.models.types import Coordinate
from src.utils.repository.base import RepositoryABC
from src.utils.repository.exceptions import (
    IntegrityError,
    MultipleResultsFound,
    NoResultFound,
    RepositoryException,
)
from src.utils.repository.sqlalchemy.loads import LoadDict, apply_loads


@dataclass(frozen=True, slots=True)
class PaginatedResult[SELECT_TYPE: tuple]:
    query: Select[SELECT_TYPE]
    total_count: int


class SQLAlchemyRepository[MODEL, ID](RepositoryABC[MODEL, ID]):
    model: type[BASE_MODEL_co]
    id_field_name: str = "id"

    def __init__(self, session: AsyncSession) -> None:
        super().__init__()
        self.session = session

    async def get(self, *, load_fields: list[str] | None = None, **filters) -> MODEL:
        query = select(self.model).filter_by(**filters)
        if load_fields:
            loads = [
                LoadDict(
                    model=self.model,
                    fields=load_fields,
                )
            ]
            query = apply_loads(query, loads)

        try:
            result = await self.session.execute(query)
        except DBAPIError as e:
            raise RepositoryException from e

        try:
            return result.scalar_one()
        except MultipleResultsFoundSA as e:
            raise MultipleResultsFound from e
        except NoResultFoundSA as e:
            raise NoResultFound from e

    async def get_or_none(
        self, *, load_fields: list[str] | None = None, **filters
    ) -> MODEL | None:
        try:
            return await self.get(**filters, load_fields=load_fields)
        except NoResultFound, MultipleResultsFound:
            return None

    async def get_by_id(self, id_: ID, load_fields: list[str] | None = None) -> MODEL:
        result = await self.get(**{self.id_field_name: id_}, load_fields=load_fields)
        return result

    async def exists(self, **filters) -> bool:
        query = select(1).select_from(self.model).filter_by(**filters)

        result = await self.session.execute(query)

        return bool(result.scalars().first())

    async def find_all(
        self,
        order_by: list[str] | None = None,
        load_fields: list[str] | None = None,
    ) -> list[MODEL]:
        query = select(self.model)
        if order_by:
            ordering_fields = []
            for field_name in order_by:
                if field_name.startswith("-"):
                    field = getattr(self.model, field_name[1:]).desc()
                else:
                    field = getattr(self.model, field_name)
                ordering_fields.append(field)

            query = query.order_by(*ordering_fields)

        if load_fields:
            loads = [
                LoadDict(
                    model=self.model,
                    fields=load_fields,
                )
            ]
            query = apply_loads(query, loads)

        result = await self.session.execute(query)

        return list(result.scalars().all())

    async def filter(
        self,
        *,
        order_by: list[str] | None = None,
        load_fields: list[str] | None = None,
        **filters,
    ) -> list[MODEL]:
        query = select(self.model).filter_by(**filters)

        if order_by:
            ordering_fields = []
            for field_name in order_by:
                if field_name.startswith("-"):
                    field = getattr(self.model, field_name[1:]).desc()
                else:
                    field = getattr(self.model, field_name)
                ordering_fields.append(field)

            query = query.order_by(*ordering_fields)

        if load_fields:
            loads = [
                LoadDict(
                    model=self.model,
                    fields=load_fields,
                )
            ]
            query = apply_loads(query, loads)

        result = await self.session.execute(query)

        return list(result.scalars().all())  # pyright: ignore

    async def filter_paginate(
        self,
        *,
        limit: int,
        offset: int,
        load_fields: list[str] | None = None,
        order_by: list[str] | None = None,
        **filters,
    ) -> tuple[list[MODEL], int]:
        query = select(self.model)
        if filters:
            query = query.filter_by(**filters)
        if load_fields:
            loads = [
                LoadDict(
                    model=self.model,
                    fields=load_fields,
                )
            ]
            query = apply_loads(query, loads)

        if order_by:
            ordering_fields = []
            for field_name in order_by:
                if field_name.startswith("-"):
                    field = getattr(self.model, field_name[1:]).desc()
                else:
                    field = getattr(self.model, field_name)
                ordering_fields.append(field)

            query = query.order_by(*ordering_fields)

        paginated_query = await self.paginate_query(query, offset, limit)

        result = await self.session.execute(paginated_query.query)
        result = result.scalars().all()

        if not result:
            raise NoResultFound

        return result, paginated_query.total_count  # pyright: ignore

    async def get_or_create(
        self,
        data: Sequence[dict],
        index_elements: Sequence[str],
        returning: Sequence[str] | None = None,
    ) -> Sequence[MODEL]:
        returning_cols = (
            [getattr(self.model, ret_col) for ret_col in returning]
            if returning
            else [self.model.__table__.columns]
        )

        search = [
            and_(*(getattr(self.model, el) == row[el] for el in index_elements))
            for row in data
        ]
        filter = or_(*search)

        prepared_data = [self._prepare_data(d) for d in data]

        stmt = (
            insert(self.model)
            .values(prepared_data)
            .on_conflict_do_nothing(
                index_elements=index_elements,
            )
            .returning(*returning_cols)  # type: ignore
        )

        try:
            await self.session.execute(stmt)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException from e

        query = (
            select(
                *returning_cols,  # type: ignore
            )
            .select_from(self.model)
            .where(filter)
        )
        result = await self.session.execute(query)

        return result.all()

    async def create_or_nothing(
        self,
        data: Sequence[dict[str, Any]],
        index_elements: Sequence[str],
        returning: Sequence[str] | None = None,
        **kwargs,
    ) -> Sequence[MODEL]:
        returning_cols = (
            [getattr(self.model, ret_col) for ret_col in returning]
            if returning
            else [self.model.__table__.columns]
        )

        prepared_data = [self._prepare_data(d) for d in data]

        stmt = insert(self.model).values(prepared_data)

        stmt = stmt.on_conflict_do_nothing(
            index_elements=index_elements,
        ).returning(
            *returning_cols  # type: ignore
        )

        try:
            result = await self.session.execute(stmt)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException from e

        return result.all()

    async def bulk_create(
        self,
        data: Sequence[dict[str, Any]],
        on_conflict: Literal["do_nothing"] | None = None,
        index_elements: Sequence[str] | None = None,
        render_nulls: bool = False,
        **kwargs,
    ) -> None:
        # render_nulls - обязует проставлять необязательные поля в None. Но в таком случае server_default слетают

        prepared_data = [self._prepare_data(d) for d in data]

        stmt = insert(self.model).execution_options(render_nulls=render_nulls)
        if on_conflict:
            stmt = stmt.on_conflict_do_nothing(index_elements=index_elements)

        try:
            await self.session.execute(stmt, prepared_data)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException("Ошибка при добавлении") from e

    async def create(self, data: dict[str, Any], **kwargs) -> MODEL:
        prepared_data = self._prepare_data(data)
        stmt = insert(self.model).values(**prepared_data).returning(self.model)

        try:
            result = await self.session.execute(stmt)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException("Ошибка при добавлении") from e

        return result.scalar_one()

    async def create_or_update(
        self,
        data: Sequence[dict[str, Any]],
        index_elements: Sequence[str],
        returning: Sequence[str] | None = None,
        render_nulls: bool = False,
        **kwargs,
    ) -> Sequence[MODEL]:
        returning_cols = (
            [getattr(self.model, ret_col) for ret_col in returning]
            if returning
            else [self.model.__table__.columns]
        )

        prepared_data = [self._prepare_data(d) for d in data]

        stmt = insert(self.model).values(prepared_data)
        update_columns = {
            column.name: stmt.excluded[column.name]
            for column in self.model.__table__.columns
            if column.name not in ["id", "created_at"]
        }

        stmt = stmt.on_conflict_do_update(
            index_elements=index_elements,
            set_=update_columns,
        ).returning(
            *returning_cols  # type: ignore
        )

        try:
            result = await self.session.execute(stmt)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException from e

        return result.all()

    async def update_by_filters(self, data: dict[str, Any], **filters) -> list[MODEL]:
        prepared_data = self._prepare_data(data)
        stmt = (
            update(self.model)
            .filter_by(**filters)
            .values(**prepared_data)
            .returning(self.model)
        )

        try:
            result = await self.session.execute(stmt)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException("Ошибка при обновлении") from e

        result = result.scalars().all()

        if not result:
            raise NoResultFound

        return result

    async def update(self, record_id: ID, data: dict[str, Any], **kwargs) -> MODEL:
        prepared_data = self._prepare_data(data)
        stmt = (
            update(self.model)
            .filter_by(**{self.id_field_name: record_id})
            .values(**prepared_data)
            .returning(self.model)
        )

        try:
            result = await self.session.execute(stmt)
        except IntegrityErrorSA as e:
            raise IntegrityError(error_info=e.orig.args[0]) from e
        except DBAPIError as e:
            raise RepositoryException("Ошибка при обновлении") from e

        try:
            return result.scalar_one()
        except MultipleResultsFoundSA as e:
            raise MultipleResultsFound from e
        except NoResultFoundSA as e:
            raise NoResultFound from e

    async def delete(self, record_id: ID, **kwargs) -> int:
        stmt = (
            delete(self.model)
            .filter_by(**{self.id_field_name: record_id})
            .returning(self.model)
        )
        result = await self.session.execute(stmt)
        try:
            return len(result.one())
        except NoResultFoundSA as e:
            raise NoResultFound from e
        except MultipleResultsFoundSA as e:
            raise MultipleResultsFound from e

    async def bulk_delete_by_filter(self, **filters) -> int:
        stmt = delete(self.model).filter_by(**filters).returning(self.model)
        result = await self.session.execute(stmt)
        return len(result.scalars().all())

    async def bulk_delete_by_ids(self, records_ids: list[ID]) -> int:
        stmt = (
            delete(self.model)
            .where(getattr(self.model, self.id_field_name).in_(records_ids))
            .returning(self.model)
        )
        result = await self.session.execute(stmt)
        return len(result.scalars().all())

    async def paginate_query[SELECT_TYPE: tuple](
        self,
        query: Select[SELECT_TYPE],
        offset: int | None = None,
        limit: int | None = None,
    ) -> PaginatedResult[SELECT_TYPE]:
        count_query = select(func.count()).select_from(query.subquery())
        count = await self.session.execute(count_query)
        count = count.scalar_one()

        paginated_query = query.limit(limit).offset(offset)

        return PaginatedResult(query=paginated_query, total_count=count)

    @classmethod
    async def create_materialized_view[SELECT_TYPE: tuple](
        cls, query: Select[SELECT_TYPE] | TextClause | str, view_name: str
    ) -> None:
        """
        Создать Materialized View

        :param query: Запрос
        :param view_name: Название представления
        """

        if isinstance(query, Select):
            text_query = str(query.compile(compile_kwargs={"literal_binds": True}))
        else:
            text_query = str(query)

        stmt = f"CREATE MATERIALIZED VIEW IF NOT EXISTS {view_name} AS {text_query}"
        async with async_session_maker() as session:
            await session.execute(text(stmt))
            await session.commit()

    @classmethod
    async def refresh_materialized_view(
        cls,
        view_name: str,
        *,
        concurrently: bool = False,
        with_analyze: bool = False,
    ) -> None:
        """
        Обновить данные в Materialized View

        :param view_name: Название представления
        :param concurrently: Выполнить конкурентно? Без блокировки view на чтение
        :param with_analyze: С последующим сбором статистики?
        """

        stmt = "REFRESH MATERIALIZED VIEW {concurrently} {view_name}".format(
            view_name=view_name, concurrently="CONCURRENTLY" if concurrently else ""
        )
        analyze_stmt = f"ANALYZE {view_name}"

        async with async_session_maker() as session:
            await session.execute(text(stmt))
            if with_analyze:
                await session.execute(text(analyze_stmt))

            await session.commit()

    @classmethod
    async def check_connection(cls) -> None:
        async with async_session_maker() as session:
            await session.execute(text("SELECT 1"))

    @staticmethod
    def _prepare_data(data: dict[str, Any]) -> dict[str, Any]:
        prepared_data = {}
        for key, value in data.items():
            if isinstance(value, Coordinate):
                coords = value.to_sqlalchemy()
            elif isinstance(value, dict) and (
                "latitude" in value or "longitude" in value
            ):
                coords = Coordinate.to_sqlalchemy_params(
                    value["longitude"], value["latitude"]
                )
            else:
                prepared_data[key] = value
                continue

            prepared_data[key] = coords

        return prepared_data
