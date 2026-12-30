from pydantic import Field

from src.core.config.base import AuthSettings, EmailSettings
from src.utils.enums import SecondsTo


class EmailSettingsDev(EmailSettings):
    BACKEND: str = Field(default="src.service.mail.EmailConsoleBackend")
    USE_SSL: bool | None = Field(default=True)


class AuthSettingsDev(AuthSettings):
    JWT_ACCESS_TOKEN_LIFETIME: int = Field(default=SecondsTo.ONE_WEEK * 2)
    PASSWORD_VALIDATORS: list[str] = Field(default_factory=list)
