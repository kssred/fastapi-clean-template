import asyncio
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.core.config.base import CacheSettings
from src.middlewares.cache import CacheMiddleware
from src.service.cache import CacheService
from src.service.cache.backend import (
    CacheBackend,
    InMemoryBackend,
    RedisBackend,
    SQLiteBackend,
)
from src.service.cache.context import CacheMode, cache_mode_var
from src.service.cache.exceptions import CacheBackendError
from src.utils.enums import SecondsTo


class User(BaseModel):
    id: int


class InMemoryCacheTests(unittest.IsolatedAsyncioTestCase):
    def create_backend(self) -> CacheBackend:
        """Создать локальное хранилище для общих проверок кеширования"""

        return InMemoryBackend()

    async def asyncSetUp(self) -> None:
        """Выделить отдельное пространство ключей для теста"""

        self.backend = self.create_backend()
        self.cache = CacheService(
            self.backend,
            CacheSettings(
                PREFIX=self.id(), ENABLED=True, LOCK_TIMEOUT=10, LOCK_WAIT_TIMEOUT=2
            ),
        )
        self.addAsyncCleanup(self.cache.close)

    async def test_arguments_and_groups(self) -> None:
        """Проверить эквивалентные аргументы, модели и сброс всех страниц"""

        calls = 0

        @self.cache.cached("list")
        async def users(user: User, page: int = 1) -> list[User]:
            """Вернуть список с учётом номера страницы"""

            nonlocal calls
            calls += 1
            return [User(id=user.id + page)]

        await users(User(id=1))
        self.assertEqual(await users(page=1, user=User(id=1)), [User(id=2)])
        await users(User(id=2))
        await users(User(id=1), 2)
        self.assertEqual(calls, 3)
        await self.cache.set("count", "all", 4)
        await self.cache.invalidate("list", "count")
        self.assertIsNone(await self.cache.get("count", "all"))
        await users(User(id=1))
        await users(User(id=1), 2)
        self.assertEqual(calls, 5)

    async def test_manual(self) -> None:
        """Проверить ручные операции и пустые значения"""

        for value in (None, False, 0, [], {}):
            await self.cache.set("manual", "key", value)
            self.assertEqual(
                await self.cache.get("manual", "key", default="miss"), value
            )
        await self.cache.set("manual", "key", User(id=3), ttl=15)
        self.assertEqual(
            await self.cache.get("manual", "key", as_type=User), User(id=3)
        )
        await self.cache.delete("manual", "key")
        self.assertIsNone(await self.cache.get("manual", "key"))

    async def test_concurrent_calls(self) -> None:
        """Пересчитать один ключ только один раз для одновременных запросов"""

        loader = AsyncMock(return_value=None)
        await asyncio.gather(
            *(self.cache.get_or_set("group", "key", loader) for _ in range(20))
        )
        loader.assert_awaited_once()

    async def test_invalidation_during_load(self) -> None:
        """Исключить попадание устаревшего результата в новую версию"""

        async def load() -> int:
            """Сменить версию до завершения вычисления"""

            await self.cache.invalidate("group")
            await self.cache.set("group", "key", 2)
            return 1

        self.assertEqual(await self.cache.get_or_set("group", "key", load), 1)
        self.assertEqual(await self.cache.get("group", "key"), 2)

    async def test_lock_owner(self) -> None:
        """Запретить старому владельцу запись и снятие чужой блокировки"""

        self.assertTrue(await self.backend.acquire("entry", "new", 10))
        await self.backend.set("entry", b"42", 10, "old")
        await self.backend.release("entry", "old")
        self.assertIsNone(await self.backend.get("entry"))
        self.assertFalse(await self.backend.acquire("entry", "other", 10))

    async def test_failures(self) -> None:
        """Отличать ошибки Redis от исключений бизнес-логики"""

        loader = AsyncMock(side_effect=RedisError("loader"))
        with self.assertRaisesRegex(RedisError, "loader"):
            await self.cache.get_or_set("group", "key", loader)
        loader.assert_awaited_once()
        with (
            patch.object(self.backend, "version", side_effect=CacheBackendError()),
            self.assertLogs("src.service.cache"),
        ):
            self.assertEqual(
                await self.cache.get_or_set("group", "key", AsyncMock(return_value=4)),
                4,
            )

    async def test_http(self) -> None:
        """Проверить вложенные вызовы, изоляцию запросов и приоритет no-store"""

        app = FastAPI()
        app.add_middleware(CacheMiddleware)
        calls = {"normal": 0, "ignore": 0}

        @self.cache.cached("inner")
        async def inner() -> int:
            """Посчитать обращения к источнику данных"""

            calls["normal"] += 1
            return calls["normal"]

        @self.cache.cached("fixed", respect_no_cache=False)
        async def fixed() -> int:
            """Игнорировать обновление, сохраняя поддержку no-store"""

            calls["ignore"] += 1
            return calls["ignore"]

        @app.get("/")
        @self.cache.cached("outer")
        async def route() -> list[int]:
            """Вызвать оба вложенных метода"""

            await asyncio.sleep(0)
            return [await inner(), await fixed()]

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            self.assertEqual((await client.get("/")).json(), [1, 1])
            self.assertEqual(
                (
                    await client.get(
                        "/", headers={"Cache-Control": "private, No-Cache"}
                    )
                ).json(),
                [2, 1],
            )
            self.assertEqual(
                (await client.get("/", headers={"No-Cache": "true"})).json(), [3, 1]
            )
            fresh, cached = await asyncio.gather(
                client.get("/", headers={"Cache-Control": "no-cache, no-store"}),
                client.get("/"),
            )
            self.assertEqual(fresh.json(), [4, 2])
            self.assertEqual(cached.json(), [3, 1])
            self.assertEqual((await client.get("/")).json(), [3, 1])
        self.assertEqual(cache_mode_var.get(), CacheMode.DEFAULT)

    async def test_manual_modes(self) -> None:
        """Сохранить приоритет отключения и восстановить внешний режим"""

        await self.cache.set("group", "key", 1)
        with self.cache.refresh():
            self.assertIsNone(await self.cache.get("group", "key"))
            await self.cache.set("group", "key", 2)
            with self.cache.bypass(), self.cache.refresh():
                await self.cache.set("group", "key", 3)
        self.assertEqual(await self.cache.get("group", "key"), 2)

    async def test_corrupted_value(self) -> None:
        """Заменить повреждённую запись свежим результатом"""

        key = await self.cache._key("list", "1")
        await self.backend.set(key, b"{", 10)
        loader = AsyncMock(return_value=42)
        with self.assertLogs("src.service.cache"):
            self.assertEqual(
                await self.cache.get_or_set("list", "1", loader, as_type=int), 42
            )
        self.assertEqual(await self.cache.get("list", "1"), 42)
        loader.assert_awaited_once()

    async def test_wait_timeout(self) -> None:
        """Выполнить функцию без перезаписи данных при занятой блокировке"""

        self.cache.config.LOCK_WAIT_TIMEOUT = 0
        key = await self.cache._key("list", "1")
        await self.backend.acquire(key, "other", 10)
        loader = AsyncMock(return_value=42)
        self.assertEqual(await self.cache.get_or_set("list", "1", loader), 42)
        self.assertIsNone(await self.backend.get(key))
        self.assertFalse(await self.backend.acquire(key, "another", 10))
        loader.assert_awaited_once()

    async def test_disabled(self) -> None:
        """Обойти Redis и построение ключей при отключённом сервисе"""

        self.cache.config.ENABLED = False

        @self.cache.cached("list", ttl=SecondsTo.ONE_MINUTE)
        async def load(value: object) -> int:
            """Принять аргумент без сериализации"""

            return 42

        with patch.object(self.backend, "version") as version:
            self.assertEqual(await load(object()), 42)
            await self.cache.set("list", "1", 1)
            self.assertIsNone(await self.cache.get("list", "1"))
            version.assert_not_called()

    async def test_excluded_argument(self) -> None:
        """Исключить сервис из ключа и сохранить различия между организациями"""

        @self.cache.cached("list", exclude=("service",))
        async def load(service: object, organization_id: int) -> int:
            """Вернуть идентификатор организации"""

            return organization_id

        self.assertEqual(await load(object(), 1), 1)
        self.assertEqual(await load(object(), 2), 2)

    async def test_one_fallback_per_worker(self) -> None:
        """После таймаута выполнить один локальный запрос без записи в Redis"""

        key = await self.cache._key("list", "1")
        await self.backend.acquire(key, "other", 10)
        self.cache.config.LOCK_WAIT_TIMEOUT = 1
        loader = AsyncMock(return_value=7)
        values = await asyncio.gather(
            *(self.cache.get_or_set("list", "1", loader) for _ in range(10))
        )
        self.assertEqual(values, [7] * 10)
        loader.assert_awaited_once()
        self.assertIsNone(await self.backend.get(key))
        self.assertFalse(await self.backend.acquire(key, "another", 10))

    async def test_cancellation(self) -> None:
        """Изолировать отмену ожидающего и заменить отменённого владельца"""

        started = asyncio.Event()

        async def load() -> int:
            """Занять ключ до отмены запроса"""

            started.set()
            await asyncio.Event().wait()
            return 1

        first = asyncio.create_task(self.cache.get_or_set("list", "1", load))
        await asyncio.wait_for(started.wait(), 1)
        loader = AsyncMock(return_value=42)
        second = asyncio.create_task(self.cache.get_or_set("list", "1", loader))
        third = asyncio.create_task(self.cache.get_or_set("list", "1", loader))
        await asyncio.sleep(0.05)
        second.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await second
        self.assertFalse(first.done())
        self.assertFalse(third.done())
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.assertEqual(await asyncio.wait_for(third, 1), 42)
        loader.assert_awaited_once()

    async def test_invalidate_while_pending(self) -> None:
        """Не присоединять запрос новой версии к старому локальному вычислению"""

        started = asyncio.Event()
        finish = asyncio.Event()

        async def load() -> int:
            """Завершить старый запрос после инвалидации"""

            started.set()
            await finish.wait()
            return 1

        first = asyncio.create_task(self.cache.get_or_set("list", "1", load))
        await asyncio.wait_for(started.wait(), 1)
        await self.cache.invalidate("list")
        self.assertEqual(
            await asyncio.wait_for(
                self.cache.get_or_set("list", "1", AsyncMock(return_value=2)), 1
            ),
            2,
        )
        finish.set()
        self.assertEqual(await first, 1)
        self.assertEqual(await self.cache.get("list", "1"), 2)


class SQLiteCacheTests(InMemoryCacheTests):
    def create_backend(self) -> SQLiteBackend:
        """Создать отдельный файл SQLite для общих проверок кеширования"""

        directory = self.enterContext(tempfile.TemporaryDirectory())
        return SQLiteBackend(
            Path(directory) / "cache.sqlite3",
            max_size=100,
            cleanup_interval=60,
            busy_timeout=1000,
        )


class RedisServerTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        """Поднять одноразовый Redis без TCP и сохранения данных"""

        executable = shutil.which("redis-server")
        if not executable:
            raise unittest.SkipTest("Требуется redis-server")
        directory = cls.enterClassContext(tempfile.TemporaryDirectory())
        cls.socket_path = str(Path(directory) / "cache.sock")
        server = subprocess.Popen(
            [
                executable,
                "--port",
                "0",
                "--unixsocket",
                cls.socket_path,
                "--save",
                "",
                "--appendonly",
                "no",
                "--dir",
                directory,
                "--loglevel",
                "warning",
            ],
        )
        cls.addClassCleanup(server.wait, timeout=5)
        cls.addClassCleanup(server.terminate)
        for _ in range(100):
            if server.poll() is not None:
                break
            if Path(cls.socket_path).exists():
                return
            time.sleep(0.02)
        raise RuntimeError("Не запустился тестовый Redis")


class RedisCacheTests(InMemoryCacheTests, RedisServerTests):
    def create_backend(self) -> RedisBackend:
        """Подключить тестовый Redis для общих проверок кеширования"""

        self.client = Redis(unix_socket_path=self.socket_path)
        return RedisBackend(self.client, prefix=self.id())

    async def test_redis_ttl(self) -> None:
        """Передать время жизни записи в Redis"""

        await self.cache.set("manual", "key", 1, ttl=15)
        key = await self.cache._key("manual", "key")
        self.assertTrue(0 < await self.client.ttl(key) <= 15)

    async def test_redis_error(self) -> None:
        """Сохранить исходную причину ошибки хранилища"""

        with (
            patch.object(
                self.client, "get", new=AsyncMock(side_effect=RedisError("offline"))
            ),
            self.assertRaises(CacheBackendError) as error,
        ):
            await self.backend.get("key")
        self.assertIsInstance(error.exception.__cause__, RedisError)

    def another_worker(self) -> CacheService:
        """Создать независимый кеш с собственным пулом и тем же Redis"""

        backend = RedisBackend(
            Redis(unix_socket_path=self.socket_path), prefix=self.id()
        )
        service = CacheService(backend, self.cache.config.model_copy())
        self.addAsyncCleanup(service.close)
        return service

    async def test_shared_subscription(self) -> None:
        """Проверить общую подписку для нескольких ключей и её закрытие"""

        client = self.client
        with patch.object(client, "pubsub", wraps=client.pubsub) as subscribe:
            await asyncio.wait_for(
                asyncio.gather(self.backend.wait("first"), self.backend.wait("second")),
                2,
            )
            subscribe.assert_called_once()
            await self.backend.close()
            await asyncio.wait_for(self.backend.wait("third"), 2)
            self.assertEqual(subscribe.call_count, 2)

    async def test_pubsub(self) -> None:
        """Дождаться результата другого воркера без периодических чтений Redis"""

        worker = self.another_worker()
        started = asyncio.Event()
        finish = asyncio.Event()

        async def load() -> int:
            """Удерживать блокировку до подключения второго воркера"""

            started.set()
            await finish.wait()
            return 42

        first = asyncio.create_task(self.cache.get_or_set("group", "key", load))
        await asyncio.wait_for(started.wait(), 1)
        fallback = AsyncMock(return_value=-1)
        with (
            patch.object(worker.backend, "get", wraps=worker.backend.get) as read,
            patch.object(
                worker.backend, "acquire", wraps=worker.backend.acquire
            ) as acquire,
        ):
            followers = asyncio.gather(
                *(worker.get_or_set("group", "key", fallback) for _ in range(10))
            )
            await asyncio.sleep(0.25)
            self.assertEqual(acquire.await_count, 1)
            self.assertEqual(read.await_count, 1)
            finish.set()
            self.assertEqual(await first, 42)
            self.assertEqual(await asyncio.wait_for(followers, 1), [42] * 10)
            self.assertEqual(read.await_count, 2)
            fallback.assert_not_awaited()

    async def test_missed_notification(self) -> None:
        """Перечитать готовое значение по таймауту при потере сообщения"""

        entry = await self.cache._key("list", "1")
        await self.backend.acquire(entry, "other", 10)
        self.cache.config.LOCK_WAIT_TIMEOUT = 1
        loader = AsyncMock(return_value=-1)
        waiter = asyncio.create_task(self.cache.get_or_set("list", "1", loader))
        await asyncio.sleep(0.1)
        await self.client.set(entry, b"42")
        self.assertEqual(await asyncio.wait_for(waiter, 2), 42)
        loader.assert_not_awaited()

    async def test_expired_lock(self) -> None:
        """После аварийного завершения владельца дождаться истечения ключа"""

        entry = await self.cache._key("list", "1")
        await self.client.set(f"{entry}:lock", "lost", px=200)
        result = await asyncio.wait_for(
            self.cache.get_or_set("list", "1", AsyncMock(return_value=42)), 1
        )
        self.assertEqual(result, 42)
        self.assertEqual(await self.cache.get("list", "1"), 42)


class RedisRepositoryTests(RedisServerTests):
    async def test_updates(self) -> None:
        """Сохранить тип, параллельные изменения и TTL при повторных обновлениях"""

        from typing import NamedTuple

        from src.utils.repository.exceptions import NoResultFound
        from src.utils.repository.redis import RedisRepository

        class Record(NamedTuple):
            first: int
            second: int

        class Records(RedisRepository[Record]):
            base_key = "records"
            model = Record

        async with Redis(unix_socket_path=self.socket_path) as client:
            records = Records(client)
            with self.assertRaises(NoResultFound):
                await records.update("1", {"first": 1}, ["first"])
            await records.create("1", Record(0, 0), ex=60)
            await asyncio.gather(
                records.update("1", {"first": 1}, ["first"]),
                records.update("1", {"second": 2}, ["second"]),
            )
            self.assertIsInstance(await records.get("1"), Record)
            self.assertEqual(await records.get("1"), Record(1, 2))
            self.assertTrue(0 < await client.ttl("records:1") <= 60)
            await records.update("1", {"first": 3}, ["first"], ex=10)
            self.assertTrue(0 < await client.ttl("records:1") <= 10)
            self.assertEqual(await records.filter("*"), [{"records:1": Record(3, 2)}])
            await records.close()
            self.assertTrue(await records.exists("1"))
            await records.delete("1")
            self.assertFalse(await records.exists("1"))
