from typing import Literal

from src.core.config.base import EmailSettings, LogSettings


class EmailSettingsProd(EmailSettings):
    BACKEND: str = "src.service.mail.email.backend.EmailSMTPBackend"
    USE_SSL: bool | None = True


class LogSettingsProd(LogSettings):
    LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "ERROR"
