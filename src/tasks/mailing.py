from src.core.taskiq import broker
from src.service.mail import get_email_service
from src.tasks.retry import is_retryable_delivery_error
from src.utils.asyncio import run_in_threadpool
from src.utils.helpers import async_retry


@broker.task
@async_retry((2, 4), retry_if=is_retryable_delivery_error)
async def send_mail(
    subject: str, body: str, recipients: list[str], fail_silently: bool = False
) -> int:
    """
    Отправить письмо в отдельном потоке воркера

    :param subject: Тема письма
    :param body: Текст письма
    :param recipients: Адреса получателей
    :param fail_silently: Подавлять ошибки почтового бэкенда
    :return: Количество отправленных писем
    """

    return await run_in_threadpool(
        get_email_service().send_email,
        subject=subject,
        body=body,
        recipients=recipients,
        fail_silently=fail_silently,
    )
