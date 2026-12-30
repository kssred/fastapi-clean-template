import asyncio
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.service.cache.backend import SQLiteBackend
from src.service.cache.exceptions import CacheBackendError


class SQLiteBackendTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        """Открыть доступ к одному файлу кеша через два экземпляра хранилища"""

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cache.sqlite3"
        self.first = SQLiteBackend(
            self.path, max_size=2, cleanup_interval=60, busy_timeout=1000
        )
        self.second = SQLiteBackend(
            self.path, max_size=2, cleanup_interval=60, busy_timeout=1000
        )
        self.addAsyncCleanup(self.first.close)
        self.addAsyncCleanup(self.second.close)

    async def test_concurrent_acquire(self) -> None:
        """При одновременном захвате разрешить запись только одному владельцу"""

        results = await asyncio.gather(
            self.first.acquire("key", "first", 10),
            self.second.acquire("key", "second", 10),
        )
        self.assertEqual(sum(results), 1)

    async def test_release(self) -> None:
        """Снять только указанную блокировку при совпадении владельца"""

        self.assertTrue(await self.first.acquire("key", "first", 10))
        self.assertTrue(await self.first.acquire("other", "first", 10))
        await self.second.release("key", "second")
        self.assertFalse(await self.second.acquire("key", "second", 10))
        await self.first.release("key", "first")
        self.assertTrue(await self.second.acquire("key", "second", 10))
        self.assertFalse(await self.second.acquire("other", "second", 10))

    async def test_expired_lock(self) -> None:
        """В момент истечения срока передать блокировку и защитить от старого владельца"""

        with patch.object(SQLiteBackend, "_now_ms", return_value=1000) as clock:
            self.assertTrue(await self.first.acquire("key", "first", 1))
            clock.return_value = 1999
            self.assertFalse(await self.second.acquire("key", "second", 10))
            clock.return_value = 2000
            self.assertTrue(await self.second.acquire("key", "second", 10))
            await self.first.release("key", "first")
            self.assertFalse(await self.first.acquire("key", "first", 1))

    async def test_persistence(self) -> None:
        """Сохранить данные и версии при закрытии и повторном открытии файла"""

        version = await self.first.version("group")
        await self.first.set("key", b"value", 60)
        await self.first.close()
        self.assertEqual(await self.first.get("key"), b"value")
        self.assertEqual(await self.first.version("group"), version)
        await self.second.invalidate(["group"])
        self.assertNotEqual(await self.first.version("group"), version)

    async def test_fifo(self) -> None:
        """Сохранить порядок вставки при чтении, обновлении и совпадении времени"""

        with patch.object(SQLiteBackend, "_now_ms", return_value=1000):
            await self.first.set("a", b"1", 10)
            await self.second.set("b", b"2", 10)
            await self.first.set("a", b"3", 10)
            self.assertEqual(await self.second.get("a"), b"3")
            await self.first.set("c", b"4", 10)
            self.assertIsNone(await self.first.get("a"))
            self.assertEqual(await self.first.get("b"), b"2")
            self.assertEqual(await self.first.get("c"), b"4")

    async def test_expired_before_fifo(self) -> None:
        """Удалить просроченную запись раньше самой старой актуальной"""

        with patch.object(SQLiteBackend, "_now_ms", return_value=1000) as clock:
            await self.first.set("a", b"1", 10)
            await self.first.set("b", b"2", 1)
            clock.return_value = 2000
            self.assertIsNone(await self.second.get("b"))
            await self.second.set("c", b"3", 10)
            self.assertEqual(await self.first.get("a"), b"1")

    async def test_stale_write(self) -> None:
        """Запретить запись после истечения срока, ручной записи или удаления"""

        with patch.object(SQLiteBackend, "_now_ms", return_value=1000) as clock:
            await self.first.acquire("key", "old", 1)
            clock.return_value = 2000
            await self.first.set("key", b"late", 10, "old")
            self.assertIsNone(await self.second.get("key"))
            await self.first.acquire("key", "next", 10)
            await self.second.set("key", b"manual", 10)
            await self.first.set("key", b"late", 10, "next")
            self.assertEqual(await self.second.get("key"), b"manual")
            self.assertTrue(await self.first.acquire("key", "last", 10))
            await self.second.delete("key")
            await self.first.set("key", b"late", 10, "last")
            self.assertIsNone(await self.second.get("key"))

    async def test_rollback(self) -> None:
        """Сохранить блокировку при ошибке записи данных"""

        await self.first.acquire("key", "owner", 10)
        with (
            patch("src.service.cache.backend.sqlite.backend.SET_ENTRY", "INVALID SQL"),
            self.assertRaises(CacheBackendError),
        ):
            await self.first.set("key", b"1", 10, "owner")
        self.assertFalse(await self.second.acquire("key", "other", 10))
        await self.first.set("key", b"2", 10, "owner")
        self.assertEqual(await self.second.get("key"), b"2")
        self.assertTrue(await self.second.acquire("key", "other", 10))

    async def test_wait(self) -> None:
        """Завершить ожидание при смене владельца и ограничить паузу сроком блокировки"""

        await self.second.get("key")
        with patch.object(SQLiteBackend, "_now_ms", return_value=1000) as clock:
            await self.first.acquire("key", "old", 1)

            async def replace_owner(delay: float) -> None:
                """Сменить владельца между двумя проверками блокировки"""

                self.assertAlmostEqual(delay, 0.01)
                clock.return_value = 2000
                self.assertTrue(await self.first.acquire("key", "new", 10))

            clock.return_value = 1990
            with patch("asyncio.sleep", side_effect=replace_owner) as sleep:
                await self.second.wait("key")
                sleep.assert_awaited_once()

    async def test_cleanup(self) -> None:
        """Очистить истёкшие записи и блокировки один раз за интервал на общий файл"""

        with patch.object(SQLiteBackend, "_now_ms", return_value=1000) as clock:
            await self.first.set("key", b"1", 1)
            await self.first.acquire("key", "owner", 1)
            await self.first.acquire("other", "owner", 2)
            clock.return_value = 2000
            await self.first._cleanup()
            clock.return_value = 3000
            await self.second._cleanup()
            connection = sqlite3.connect(self.path)
            self.addCleanup(connection.close)
            self.assertEqual(
                connection.execute("SELECT key FROM cache_entries").fetchall(), []
            )
            self.assertEqual(
                connection.execute("SELECT key FROM cache_locks").fetchall(),
                [("other",)],
            )
            clock.return_value = 62000
            await self.second._cleanup()
            self.assertEqual(
                connection.execute("SELECT key FROM cache_locks").fetchall(), []
            )

    async def test_background_cleanup(self) -> None:
        """Запускать очистку при первом обращении и завершать при закрытии"""

        cleaned = asyncio.Event()
        with (
            patch.object(self.first, "_cleanup_interval", 0.01),
            patch.object(self.first, "_cleanup", side_effect=cleaned.set),
        ):
            await self.first.get("key")
            await asyncio.wait_for(cleaned.wait(), timeout=2)
            await self.first.close()
            self.assertIsNone(self.first._cleanup_task)
