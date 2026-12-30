import asyncio
import unittest
from unittest.mock import patch

from src.core.config.base import CacheSettings
from src.service.cache.backend import InMemoryBackend
from src.service.cache.factory import get_cache_backend


class InMemoryBackendTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        """Подготовить кеш с лимитом в две записи"""

        self.backend = InMemoryBackend(max_size=2, cleanup_interval=0.01)
        self.addAsyncCleanup(self.backend.close)

    async def test_factory(self) -> None:
        """Выбрать локальное хранилище и его лимит через окружение"""

        with patch.dict(
            "os.environ", CACHE_BACKEND="inmemory", CACHE_MEMORY_MAX_SIZE="1"
        ):
            backend = get_cache_backend(CacheSettings())
        self.addAsyncCleanup(backend.close)
        self.assertIsInstance(backend, InMemoryBackend)
        await backend.set("a", b"1", 10)
        await backend.set("b", b"2", 10)
        self.assertIsNone(await backend.get("a"))

    async def test_lru(self) -> None:
        """Учитывать чтение и обновление при вытеснении записей"""

        await self.backend.set("a", b"1", 10)
        await self.backend.set("b", b"2", 10)
        self.assertEqual(await self.backend.get("a"), b"1")
        await self.backend.set("c", b"3", 10)
        self.assertIsNone(await self.backend.get("b"))
        await self.backend.set("a", b"4", 10)
        await self.backend.set("d", b"5", 10)
        self.assertIsNone(await self.backend.get("c"))
        self.assertEqual(await self.backend.get("a"), b"4")

    async def test_expired_before_lru(self) -> None:
        """При переполнении удалить просроченную запись раньше актуальной"""

        with patch(
            "src.service.cache.backend.inmemory.monotonic", return_value=100
        ) as clock:
            await self.backend.set("a", b"1", 60)
            await self.backend.set("b", b"2", 1)
            clock.return_value = 101
            await self.backend.set("c", b"3", 60)

            self.assertEqual(await self.backend.get("a"), b"1")
            self.assertIsNone(await self.backend.get("b"))
            self.assertEqual(await self.backend.get("c"), b"3")

    async def test_extended_ttl(self) -> None:
        """Игнорировать старый срок при обновлении и повторном создании ключа"""

        with patch(
            "src.service.cache.backend.inmemory.monotonic", return_value=100
        ) as clock:
            await self.backend.set("a", b"old", 1)
            await self.backend.set("a", b"new", 60)
            await self.backend.set("b", b"old", 1)
            await self.backend.delete("b")
            await self.backend.set("b", b"new", 60)
            clock.return_value = 102
            await self.backend.set("c", b"3", 60)

            self.assertIsNone(await self.backend.get("a"))
            self.assertEqual(await self.backend.get("b"), b"new")
            self.assertEqual(await self.backend.get("c"), b"3")

    async def test_expiration_queue_size(self) -> None:
        """Ограничить рост очереди сроков при частой перезаписи одного ключа"""

        for ttl in range(10, 110):
            await self.backend.set("a", b"1", ttl)

        self.assertLessEqual(len(self.backend._expirations), 2)
        self.assertEqual(await self.backend.get("a"), b"1")
        await self.backend.close()
        self.assertFalse(self.backend._expirations)

    async def test_expiration(self) -> None:
        """Исключить выдачу просроченных данных до фоновой очистки"""

        with patch(
            "src.service.cache.backend.inmemory.monotonic", return_value=100
        ) as clock:
            await self.backend.set("a", b"1", 10)
            await self.backend.acquire("b", "old", 10)
            clock.return_value = 110
            self.assertIsNone(await self.backend.get("a"))
            await self.backend.set("b", b"2", 10, "old")
            self.assertIsNone(await self.backend.get("b"))
            self.assertTrue(await self.backend.acquire("b", "new", 10))

    async def test_cleanup(self) -> None:
        """Освободить память старых версий и забытых блокировок без чтений"""

        with patch(
            "src.service.cache.backend.inmemory.monotonic", return_value=100
        ) as clock:
            self.assertIsNone(self.backend._cleanup_task)
            await self.backend.set("old", b"1", 10)
            await self.backend.acquire("lock", "lost", 10)
            task = self.backend._cleanup_task
            assert task is not None
            clock.return_value = 120
            await asyncio.wait_for(asyncio.shield(task), 1)
            self.assertFalse(self.backend._storage)
            self.assertFalse(self.backend._locks)
            await self.backend.set("new", b"2", 10)
            self.assertIsNot(self.backend._cleanup_task, task)

    async def test_waiters(self) -> None:
        """Пробудить всех ожидающих после записи, удаления или закрытия кеша"""

        for action in ("set", "delete", "release", "close"):
            with self.subTest(action=action):
                self.assertTrue(await self.backend.acquire("key", "owner", 10))
                waiters = asyncio.gather(
                    self.backend.wait("key"), self.backend.wait("key")
                )
                await asyncio.sleep(0)
                self.assertFalse(waiters.done())
                match action:
                    case "set":
                        await self.backend.set("key", b"1", 10, "owner")
                    case "delete":
                        await self.backend.delete("key")
                    case "release":
                        await self.backend.release("key", "owner")
                    case "close":
                        await self.backend.close()
                await asyncio.wait_for(waiters, 1)
                await self.backend.set("key", b"stale", 10, "owner")
                self.assertNotEqual(await self.backend.get("key"), b"stale")
        self.assertIsNone(self.backend._cleanup_task)
        self.assertIsNone(await self.backend.get("key"))
