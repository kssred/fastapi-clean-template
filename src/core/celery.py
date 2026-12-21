from logging.config import dictConfig

from celery.app import Celery
from celery.schedules import crontab
from celery.signals import setup_logging

from src.core.config import settings
from src.logs.config import LOG_CONFIG

REDIS_URL = f"{settings.REDIS.URL}/1"

celery_app = Celery(
    __name__,
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["src.tasks.sessions"],
    broker_connection_retry_on_startup=False,
)

celery_app.autodiscover_tasks(
    [
        "src.logs.bot",
        "src.service.auth",
        "src.service.mail",
    ]
)

celery_app.conf.beat_schedule = {
    "delete-expired-sessions": {
        "task": "src.tasks.sessions.delete_expired_sessions",
        "schedule": crontab(minute="*"),
    },
}


@setup_logging.connect
def setup_loggers(*args, **kwargs):
    dictConfig(LOG_CONFIG)
