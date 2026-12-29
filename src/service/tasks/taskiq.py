import asyncio
from typing import Any

from redis.exceptions import RedisError
from taskiq import AsyncTaskiqDecoratedTask, AsyncTaskiqTask
from taskiq.exceptions import SendTaskError

from src.core.config import settings
from src.core.taskiq import result_backend

from .base import TASK, TASK_ID, TaskEnqueueError, TaskServiceABC


class TaskiqTaskService(TaskServiceABC):
    @staticmethod
    async def create_task(
        function: AsyncTaskiqDecoratedTask[..., Any], *args, **kwargs
    ) -> str:
        """
        Поставить задачу в очередь Redis Streams

        :param function: Зарегистрированная задача Taskiq
        :param args: Позиционные аргументы задачи
        :param kwargs: Именованные аргументы задачи
        :raises TaskEnqueueError: Брокер не подтвердил постановку задачи
        :return: ID задачи
        """

        try:
            async with asyncio.timeout(settings.TASK.ENQUEUE_TIMEOUT):
                task = await function.kiq(*args, **kwargs)

        except SendTaskError as e:
            if not isinstance(e.__cause__, RedisError):
                raise
            raise TaskEnqueueError from e

        except TimeoutError as e:
            raise TaskEnqueueError from e
        return task.task_id

    @staticmethod
    async def get_task(task_id: TASK_ID) -> TASK:
        """
        Получить задачу для проверки готовности и чтения результата

        :param task_id: ID задачи
        :return: Объект задачи с доступом к результату в Redis
        """

        return AsyncTaskiqTask(str(task_id), result_backend)


taskiq_task_service = TaskiqTaskService()
