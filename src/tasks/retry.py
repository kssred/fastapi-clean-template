from smtplib import (
    SMTPException,
    SMTPRecipientsRefused,
    SMTPResponseException,
    SMTPServerDisconnected,
)

from httpx import HTTPStatusError, TransportError

from src.service.mail.exceptions import MailServiceError


def is_retryable_delivery_error(error: BaseException) -> bool:
    """
    Определить, стоит ли повторить отправку уведомления

    :param error: Ошибка HTTP или SMTP
    :return: True для временных ошибок доставки
    """

    if isinstance(error, HTTPStatusError):
        return (
            error.response.status_code in {408, 429} or error.response.is_server_error
        )

    if isinstance(error, MailServiceError):
        error = error.__cause__ or error
        error = error.__cause__ or error.__context__ or error

    if isinstance(error, SMTPResponseException):
        return 400 <= error.smtp_code < 500

    if isinstance(error, SMTPRecipientsRefused):
        return all(400 <= code < 500 for code, _ in error.recipients.values())

    if isinstance(error, SMTPException):
        return isinstance(error, SMTPServerDisconnected)

    return isinstance(error, (TransportError, ConnectionError, TimeoutError))
