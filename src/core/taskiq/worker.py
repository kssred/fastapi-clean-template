"""Зарегистрировать задачи при запуске воркера Taskiq"""

from src.core.taskiq import broker
from src.logs.bot import send_logger_notification
from src.tasks.mailing import send_mail
from src.tasks.sessions import delete_expired_sessions

__all__ = [
    "broker",
    "delete_expired_sessions",
    "send_logger_notification",
    "send_mail",
]
