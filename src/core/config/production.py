from typing import Literal

from pydantic import Field

from src.core.config.base import EmailSettings, LogSettings


class EmailSettingsProd(EmailSettings):
    BACKEND: str = Field(default="src.service.mail.email.backend.EmailSMTPBackend")
    USE_SSL: bool | None = Field(default=True)


class LogSettingsProd(LogSettings):
    LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="ERROR"
    )
