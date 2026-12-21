from logging import getLogger
from typing import Literal

from celery import shared_task
from httpx import Client

from src.core.config import settings
from src.utils.helpers import sync_retry

logger = getLogger(__name__)


@shared_task(name="send-logger-nofitication")
def send_logger_notification(
    text: str,
    *,
    group_id: int | None = None,
    topic_id: int | None = None,
    files: list[tuple[bytes, str]] | None = None,
    file_type: Literal["photo", "document"] = "photo",
) -> bool | None:
    """
    Отравить уведомление в телеграмм

    :param text: Текст сообщения
    :param topic_id: ID топика
    :param files: Список файлов (байты, название)
    :param file_type: Как отправить файлы
    """

    if settings.ENV_STATE == "TEST":
        return True

    if group_id is None:
        group_id = settings.TG.LOGGER_GROUP_ID

    try:
        send_remote_logger_notification(
            text,
            group_id=group_id,
            topic_id=topic_id,
            files=files,
            file_type="document",
        )
        return
    except Exception:
        logger.exception("Ошибка при отправе лога через внешний логер")


@sync_retry(retry=3)
def send_remote_logger_notification(
    text: str,
    *,
    group_id: int,
    topic_id: int | None = None,
    files: list[tuple[bytes, str]] | None = None,
    file_type: Literal["photo", "document"] = "photo",
) -> None:
    client = Client(base_url=settings.TG.LOGGER_REMOTE_URL.rstrip("/"))
    url = "/send"

    if files:
        request_files: list[tuple[str, tuple[str, bytes]]] | None = [
            ("files", (filename, file)) for file, filename in files
        ]
    else:
        request_files = None

    headers = {"X-Token": settings.TG.LOGGER_REMOTE_API_TOKEN}

    data = {
        "text": text,
        "group_id": group_id,
        "topic_id": topic_id,
        "file_type": file_type,
    }

    with client:
        response = client.post(url, headers=headers, data=data, files=request_files)

        response.raise_for_status()
