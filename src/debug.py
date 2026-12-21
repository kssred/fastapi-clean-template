from sqlalchemy import Delete, Insert, Select, Update

from src.database import async_engine


def print_compiled_sa_query(
    query: Select | Insert | Update | Delete, bind=None
) -> None:
    """Вывести в консоль скомпилированный запрос"""

    compiler = query.compile(bind=async_engine, compile_kwargs={"literal_binds": True})
    print(compiler.string)  # noqa: T201
