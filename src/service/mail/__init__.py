from .email.backend import (
    EmailBackendABC,
    EmailConsoleBackend,
    EmailLocmemBackend,
    EmailSMTPBackend,
)
from .email.backend.exceptions import EmailBackendError
from .email.message import EmailMessage, EmailMultiAlternatives
from .email.service import EmailService, get_email_service

email_outbox: list[EmailMessage] = []

__all__ = [
    "EmailBackendABC",
    "EmailBackendError",
    "EmailConsoleBackend",
    "EmailLocmemBackend",
    "EmailMessage",
    "EmailMultiAlternatives",
    "EmailSMTPBackend",
    "EmailService",
    "get_email_service",
]
