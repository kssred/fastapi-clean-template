import asyncio
from contextlib import suppress
from contextvars import Context
from logging import getLogger

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = getLogger(__name__)


class RedisLockSubscriber:
    """Одна подписка Redis на все ожидаемые ключи процесса"""

    def __init__(self, client: Redis, channel: str) -> None:
        """
        Подготовить подписчика на освобождение блокировок Redis

        :param client: Асинхронный клиент Redis
        :param channel: Канал уведомлений об освобождении блокировок
        """

        self._client = client
        self._channel = channel

        self._waiters: dict[bytes, set[asyncio.Event]] = {}
        self._listener_task: asyncio.Task[None] | None = None
        self._subscription_ready = asyncio.Event()

    async def wait_for_release(self, key: str) -> None:
        """
        Дождаться уведомления или истечения блокировки

        :param key: Ключ данных с версией группы
        """

        await self._ensure_subscribed()

        release_event = asyncio.Event()
        encoded_key = key.encode()

        waiters = self._waiters.setdefault(encoded_key, set())
        waiters.add(release_event)

        try:
            # Владелец мог освободить блокировку до подтверждения подписки.
            ttl = await self._client.pttl(f"{key}:lock")
            if ttl == -2:
                return

            with suppress(TimeoutError):
                async with asyncio.timeout(ttl / 1000 if ttl >= 0 else None):
                    await release_event.wait()

        finally:
            waiters.remove(release_event)
            if not waiters:
                del self._waiters[encoded_key]

    async def close(self) -> None:
        """Остановить слушателя и освободить соединение подписки"""

        if self._listener_task is not None:
            self._listener_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._listener_task

            self._subscription_ready.set()
            self._listener_task = None

    async def _ensure_subscribed(self) -> None:
        """
        Запустить слушателя и дождаться подтверждения подписки Redis

        :raises RedisError: Слушатель завершился до начала ожидания блокировки
        """

        if self._listener_task is None or self._listener_task.done():
            self._subscription_ready = asyncio.Event()
            self._listener_task = asyncio.create_task(self._listen(), context=Context())

        listener = self._listener_task
        await self._subscription_ready.wait()
        if listener.done():
            raise RedisError("Подписка на уведомления кеша недоступна")

    async def _listen(self) -> None:
        """Подтвердить подписку и будить только ожидающих нужный ключ"""

        try:
            async with self._client.pubsub() as pubsub:
                await pubsub.subscribe(self._channel)

                async for message in pubsub.listen():
                    if message["type"] == "subscribe":
                        self._subscription_ready.set()

                    elif message["type"] == "message":
                        for release_event in self._waiters.get(message["data"], ()):
                            release_event.set()
        except RedisError:
            logger.warning("Соединение с каналом кеша потеряно", exc_info=True)

        finally:
            self._subscription_ready.set()
            for waiters in self._waiters.values():
                for release_event in waiters:
                    release_event.set()
