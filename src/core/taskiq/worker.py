"""Зарегистрировать задачи при запуске воркера Taskiq"""

from taskiq import TaskiqEvents, TaskiqState

from src.core.taskiq import broker
from src.logs.bot import send_logger_notification
from src.service.cache import cache
from src.tasks.mailing import send_mail
from src.tasks.sessions import delete_expired_sessions

__all__ = [
    "broker",
    "delete_expired_sessions",
    "send_logger_notification",
    "send_mail",
]


@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def close_cache(state: TaskiqState) -> None:
    """Закрыть соединения кеша при остановке воркера"""

    await cache.close()
