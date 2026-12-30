import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from contextvars import Context
from pathlib import Path
from sqlite3 import SQLITE_BUSY, SQLITE_LOCKED
from sqlite3 import Error as SQLiteError
from uuid import uuid4

from aiosqlite import Connection, connect

from src.service.cache.exceptions import CacheBackendError
from src.utils.helpers import async_retry

from .queries import (
    ACQUIRE_LOCK,
    CLAIM_CLEANUP,
    CONSUME_LOCK,
    CREATE_VERSION,
    DELETE_ENTRY,
    DELETE_EXPIRED_ENTRIES,
    DELETE_EXPIRED_LOCKS,
    DELETE_LOCK,
    EVICT_ENTRIES,
    GET_ENTRY,
    GET_LOCK,
    GET_VERSION,
    INITIALIZE_DATABASE,
    INVALIDATE_VERSION,
    RELEASE_LOCK,
    SET_ENTRY,
)

logger = logging.getLogger(__name__)


def _is_sqlite_locked(exc: Exception) -> bool:
    """
    Проверить, вызвана ли ошибка блокировкой SQLite

    :param exc: Ошибка инициализации базы данных
    :return: Нужно ли повторить инициализацию
    """

    if not isinstance(exc, SQLiteError):
        return False

    # Младший байт расширенного кода содержит основной код ошибки SQLite.
    code = getattr(exc, "sqlite_errorcode", 0)
    return (code & 0xFF) in (SQLITE_BUSY, SQLITE_LOCKED)


class SQLiteBackend:
    def __init__(
        self, path: Path, max_size: int, cleanup_interval: int, busy_timeout: int
    ) -> None:
        """
        Подготовить файловое хранилище кеша

        :param path: Путь к файлу SQLite
        :param max_size: Максимальное количество записей
        :param cleanup_interval: Интервал очистки в секундах
        :param busy_timeout: Время ожидания освобождения SQLite в миллисекундах
        """

        self._path = path
        self._max_size = max_size
        self._cleanup_interval = cleanup_interval
        self._busy_timeout = busy_timeout

        self._connection: Connection | None = None
        self._operation_lock = asyncio.Lock()

        self._cleanup_task: asyncio.Task[None] | None = None

    async def version(self, key: str) -> str:
        """
        Получить текущую версию группы или создать новую

        :param key: Ключ версии группы
        :return: Версия группы
        """

        async with self._operation() as connection:
            async with connection.execute(GET_VERSION, (key,)) as cursor:
                entry = await cursor.fetchone()

            if entry is not None:
                return entry[0]

            await self._execute(connection, CREATE_VERSION, (key, uuid4().hex))

            async with connection.execute(GET_VERSION, (key,)) as cursor:
                entry = await cursor.fetchone()

            if entry is None:
                raise CacheBackendError

            return entry[0]

    async def invalidate(self, keys: list[str]) -> None:
        """
        Обновить версии указанных групп кеша в одной транзакции

        :param keys: Ключи версий групп
        """

        if not keys:
            return

        values = [(key, uuid4().hex) for key in keys]

        async with self._transaction() as connection:
            cursor = await connection.executemany(INVALIDATE_VERSION, values)
            await cursor.close()

    async def get(self, key: str) -> bytes | None:
        """
        Получить актуальное значение кеша

        :param key: Ключ записи
        :return: Сериализованные данные или None
        """

        async with (
            self._operation() as connection,
            connection.execute(GET_ENTRY, (key, self._now_ms())) as cursor,
        ):
            entry = await cursor.fetchone()

        return entry[0] if entry is not None else None

    async def set(
        self, key: str, data: bytes, ttl: int, owner: str | None = None
    ) -> None:
        """
        Записать значение и снять блокировку в одной транзакции

        :param key: Ключ записи
        :param data: Сериализованные данные
        :param ttl: Срок хранения в секундах
        :param owner: Владелец блокировки или None при ручной записи
        """

        async with self._transaction() as connection:
            now = self._now_ms()
            if owner is None:
                await self._execute(connection, DELETE_LOCK, (key,))
            else:
                async with connection.execute(
                    CONSUME_LOCK, (key, owner, now)
                ) as cursor:
                    if cursor.rowcount == 0:
                        return

            await self._execute(connection, DELETE_EXPIRED_ENTRIES, (now,))
            await self._execute(
                connection, SET_ENTRY, (key, data, now + ttl * 1000, now)
            )
            await self._execute(connection, EVICT_ENTRIES, (self._max_size,))

    async def delete(self, key: str) -> None:
        """Удалить значение и блокировку, чтобы прежний владелец не вернул запись"""

        async with self._transaction() as connection:
            await self._execute(connection, DELETE_ENTRY, (key,))
            await self._execute(connection, DELETE_LOCK, (key,))

    async def acquire(self, key: str, owner: str, lock_ttl: int) -> bool:
        """
        Захватить свободную или истёкшую блокировку

        :param key: Ключ записи
        :param owner: Идентификатор владельца
        :param lock_ttl: Срок блокировки в секундах
        :return: Удалось ли захватить блокировку
        """

        async with self._transaction() as connection:
            now = self._now_ms()
            expires_at = now + lock_ttl * 1000

            async with connection.execute(
                ACQUIRE_LOCK, (key, owner, expires_at, now)
            ) as cursor:
                return cursor.rowcount == 1

    async def wait(self, key: str) -> None:
        """
        Дождаться освобождения, истечения или смены владельца блокировки

        :param key: Ключ записи
        """

        owner = None
        delay = 0.05
        while True:
            async with (
                self._operation() as connection,
                connection.execute(GET_LOCK, (key,)) as cursor,
            ):
                lock = await cursor.fetchone()

            if lock is None or (owner is not None and owner != lock[0]):
                return

            owner, expires_at = lock
            remaining = (expires_at - self._now_ms()) / 1000
            if remaining <= 0:
                return

            await asyncio.sleep(min(delay, remaining))
            delay = min(delay * 2, 0.5)

    async def release(self, key: str, owner: str) -> None:
        """
        Освободить блокировку только от имени её владельца

        :param key: Ключ записи
        :param owner: Идентификатор владельца
        """

        async with self._operation() as connection:
            await self._execute(connection, RELEASE_LOCK, (key, owner))

    async def close(self) -> None:
        """Остановить фоновую очистку и закрыть соединение SQLite"""

        async with self._operation_lock:
            if self._cleanup_task is not None:
                self._cleanup_task.cancel()
                with suppress(asyncio.CancelledError):
                    await self._cleanup_task
                self._cleanup_task = None

            if self._connection is not None:
                try:
                    await self._connection.close()
                except (SQLiteError, OSError) as exc:
                    raise CacheBackendError from exc
                finally:
                    self._connection = None

    async def _get_connection(self) -> Connection:
        """
        Получить существующее соединение SQLite или создать новое
        Вызывать только под блокировкой _operation_lock

        :return: Соединение с SQLite
        """

        if self._connection is None:
            self._connection = await self._create_connection()
            self._cleanup_task = asyncio.create_task(
                self._cleanup_loop(), context=Context()
            )

        return self._connection

    async def _create_connection(self) -> Connection:
        """
        Создать и инициализировать соединение SQLite

        :return: Готовое соединение с SQLite
        """

        await asyncio.to_thread(
            self._path.parent.mkdir,
            parents=True,
            exist_ok=True,
        )

        connection = await connect(
            self._path,
            timeout=self._busy_timeout / 1000,
            isolation_level=None,
        )

        try:
            await self._initialize_db(connection)
        except BaseException:
            await connection.close()
            raise

        return connection

    @async_retry((0.05, 0.1, 0.2, 0.5), retry_if=_is_sqlite_locked)
    async def _initialize_db(self, connection: Connection) -> None:
        """
        Настроить SQLite и создать таблицы и индексы кеша

        :param connection: Соединение с SQLite
        """

        cursor = await connection.executescript(INITIALIZE_DATABASE)
        await cursor.close()

    async def _cleanup_loop(self) -> None:
        """Периодически удалять просроченные данные и блокировки до закрытия кеша"""

        while True:
            await asyncio.sleep(self._cleanup_interval)
            try:
                await self._cleanup()
            except CacheBackendError:
                logger.warning("Ошибка очистки кеша SQLite", exc_info=True)

    async def _cleanup(self) -> None:
        """Выполнить очистку один раз за интервал для всех процессов с общим файлом"""

        async with self._transaction() as connection:
            now = self._now_ms()
            cutoff = now - self._cleanup_interval * 1000
            async with connection.execute(CLAIM_CLEANUP, (now, cutoff)) as cursor:
                if cursor.rowcount == 0:
                    return

            await self._execute(connection, DELETE_EXPIRED_ENTRIES, (now,))
            await self._execute(connection, DELETE_EXPIRED_LOCKS, (now,))

    @staticmethod
    async def _execute(
        connection: Connection, query: str, params: tuple[str | bytes | int, ...]
    ) -> None:
        """Выполнить запрос без чтения результата и закрыть курсор"""

        cursor = await connection.execute(query, params)
        await cursor.close()

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[Connection]:
        """
        Выполнить операции в рамках одной транзакции SQLite

        :yield: Соединение с открытой транзакцией
        """

        async with self._operation() as connection:
            try:
                cursor = await connection.execute("BEGIN IMMEDIATE")
                await cursor.close()

                yield connection

                await connection.commit()

            except BaseException:
                await connection.rollback()
                raise

    @asynccontextmanager
    async def _operation(self) -> AsyncGenerator[Connection]:
        """
        Получить исключительный доступ к соединению SQLite

        :raises CacheBackendError: Ошибка выполнения операции
        :yield: Соединение с SQLite
        """

        async with self._operation_lock:
            try:
                connection = await self._get_connection()
                yield connection
            except (SQLiteError, OSError) as exc:
                raise CacheBackendError from exc

    @staticmethod
    def _now_ms() -> int:
        """Получить текущее время Unix в миллисекундах"""

        return time.time_ns() // 1_000_000
