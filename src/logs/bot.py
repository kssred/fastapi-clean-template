from typing import Literal

from httpx import AsyncClient

from src.core.config import settings
from src.core.taskiq import broker
from src.tasks.retry import is_retryable_delivery_error
from src.utils.helpers import async_retry


@broker.task
async def send_logger_notification(
    text: str,
    *,
    group_id: int | None = None,
    topic_id: int | None = None,
    files: list[tuple[bytes, str]] | None = None,
    file_type: Literal["photo", "document"] = "photo",
) -> bool | None:
    """
    Отправить уведомление в Telegram

    :param text: Текст сообщения
    :param group_id: ID группы
    :param topic_id: ID топика
    :param files: Список файлов (байты, название)
    :param file_type: Как отправить файлы
    """

    if settings.ENV_STATE == "TEST":
        return True

    if group_id is None:
        group_id = settings.TG.LOGGER_GROUP_ID

    await send_remote_logger_notification(
        text,
        group_id=group_id,
        topic_id=topic_id,
        files=files,
        file_type=file_type,
    )


@async_retry((2, 4), retry_if=is_retryable_delivery_error)
async def send_remote_logger_notification(
    text: str,
    *,
    group_id: int,
    topic_id: int | None = None,
    files: list[tuple[bytes, str]] | None = None,
    file_type: Literal["photo", "document"] = "photo",
) -> None:
    """
    Передать уведомление внешнему сервису логирования

    :param text: Текст сообщения
    :param group_id: ID группы
    :param topic_id: ID топика
    :param files: Список файлов (байты, название)
    :param file_type: Тип вложений
    """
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

    async with AsyncClient(
        base_url=settings.TG.LOGGER_REMOTE_URL.rstrip("/")
    ) as client:
        response = await client.post(
            url, headers=headers, data=data, files=request_files
        )

        response.raise_for_status()
