from collections.abc import Awaitable, Callable
from logging import getLogger
from typing import Any

from redis.asyncio import Redis
from redis.maint_notifications import MaintNotificationsConfig
from taskiq import TaskiqMiddleware, TaskiqResult
from taskiq.formatters.proxy_formatter import ProxyFormatter
from taskiq.message import BrokerMessage, TaskiqMessage
from taskiq.serializers import JSONSerializer, MSGPackSerializer
from taskiq_redis import RedisAsyncResultBackend, RedisStreamBroker

from src.core.config import settings

logger = getLogger("taskiq.execution")


class TaskLoggingMiddleware(TaskiqMiddleware):
    def post_execute(self, message: TaskiqMessage, result: TaskiqResult[Any]) -> None:
        """
        Записать в лог успешное завершение задачи и время выполнения

        :param message: Сообщение с именем и ID задачи
        :param result: Результат выполнения задачи
        """

        if result.is_err:
            return

        logger.info(
            "Completed task %s with ID: %s in %.2f s",
            message.task_name,
            message.task_id,
            result.execution_time,
        )


class StreamFormatter(ProxyFormatter):
    def dumps(self, message: TaskiqMessage) -> BrokerMessage:
        """
        Сериализовать задачу без преобразования бинарных вложений в текст

        :param message: Задача с аргументами и метками
        :return: Сообщение для Redis Streams
        """

        return BrokerMessage(
            task_id=message.task_id,
            task_name=message.task_name,
            message=self.broker.serializer.dumpb(message.model_dump()),
            labels=message.labels,
        )


class TaskStreamBroker(RedisStreamBroker):
    """Брокер с одной группой потребителей на поток."""

    def _ack_generator(self, id: str, queue_name: str) -> Callable[[], Awaitable[None]]:
        """
        Подтвердить задачу и удалить её содержимое из потока после выполнения

        :param id: ID сообщения Redis Streams
        :param queue_name: Имя потока
        :return: Асинхронная функция подтверждения
        """

        async def ack() -> None:
            """Удалить обработанное сообщение"""

            async with (
                Redis(connection_pool=self.connection_pool) as redis,
                redis.pipeline() as pipe,
            ):
                pipe.xack(queue_name, self.consumer_group_name, id)
                pipe.xdel(queue_name, id)

                await pipe.execute()

        return ack


result_backend = RedisAsyncResultBackend[Any](
    settings.TASK.RESULT_BACKEND_URL or settings.REDIS.URL,
    db=settings.TASK.RESULT_BACKEND_DB,
    maint_notifications_config=MaintNotificationsConfig(enabled=False),
    result_ex_time=settings.TASK.RESULT_TTL,
    serializer=JSONSerializer(),
)

broker = (
    TaskStreamBroker(
        settings.TASK.BROKER_URL or settings.REDIS.URL,
        db=settings.TASK.BROKER_DB,
        maint_notifications_config=MaintNotificationsConfig(enabled=False),
        consumer_id="0",
        unacknowledged_lock_timeout=30,
    )
    .with_serializer(MSGPackSerializer())
    .with_result_backend(result_backend)
    .with_middlewares(TaskLoggingMiddleware())
)
broker.with_formatter(StreamFormatter(broker))
