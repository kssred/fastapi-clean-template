import os
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings as PyBaseSettings
from pydantic_settings import SettingsConfigDict

from src.utils.enums import SecondsTo

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


def get_model_config(env_prefix: str = "") -> SettingsConfigDict:
    env_filename = get_env_filename_by_env_state()
    env_file = BASE_DIR / env_filename

    return SettingsConfigDict(env_file=env_file, env_prefix=env_prefix, extra="allow")


def get_env_filename_by_env_state() -> str:
    env_state = os.getenv("ENV_STATE")
    machine = os.getenv("MACHINE")

    if env_state == "TEST":
        env_filename = ".test.env"
    elif machine == "COMPOSE":
        env_filename = ".compose.env"
    else:
        env_filename = ".env"
    return env_filename


class SwaggerSettings(PyBaseSettings):
    deepLinking: bool = True
    displayOperationId: bool = True
    filter: bool | str = True
    persistAuthorization: bool = True


class EmailSettings(PyBaseSettings):
    FROM_EMAIL: str = "Clean Template <clean@template.com>"
    HOST: str | None = None
    PORT: str | None = None
    USERNAME: str | None = None
    PASSWORD: str | None = None
    BACKEND: str = "src.service.mail.EmailConsoleBackend"
    TIMEOUT: int | None = 30
    USE_TLS: bool | None = None
    USE_SSL: bool | None = None
    SSL_KEYFILE: str | None = None
    SSL_CERTFILE: str | None = None

    model_config = get_model_config("SMTP_")


class DatabaseSettings(PyBaseSettings):
    HOST: str = "localhost"
    PORT: str = "5432"
    NAME: str = "postgres"
    USERNAME: str = "postgres"
    PASSWORD: str = "postgres"

    @property
    def URL(self):
        return f"postgresql+asyncpg://{self.USERNAME}:{self.PASSWORD}@{self.HOST}:{self.PORT}/{self.NAME}"

    model_config = get_model_config("DB_")


class RedisSettings(PyBaseSettings):
    HOST: str = "localhost"
    PORT: int = 6379
    CACHE_DB: int = 3
    DATA_DB: int = 4
    BACKEND: str | None = None

    @property
    def URL(self):
        return f"redis://{self.HOST}:{self.PORT}"

    model_config = get_model_config("REDIS_")


class TaskSettings(PyBaseSettings):
    BROKER_DB: int = 1
    BROKER_URL: str | None = None

    RESULT_BACKEND_URL: str | None = None
    RESULT_BACKEND_DB: int = 2
    RESULT_TTL: int = SecondsTo.ONE_HOUR * 24

    ENQUEUE_TIMEOUT: float = SecondsTo.ONE_SECOND * 3

    model_config = get_model_config("TASK_")

    @field_validator("BROKER_URL", "RESULT_BACKEND_URL")
    @classmethod
    def validate_redis_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        """
        Проверить, что адрес Redis не задаёт номер БД

        :param value: URL брокера или хранилища результатов
        :param info: Информация о проверяемом поле
        :raises ValueError: Номер БД указан в пути или параметрах URL
        :return: Адрес подключения или None для общих настроек Redis
        """

        if not value:
            return None

        url = urlsplit(value)
        has_db_path = url.scheme != "unix" and url.path not in ("", "/")
        if has_db_path or "db" in parse_qs(url.query, keep_blank_values=True):
            name = f"TASK_{info.field_name}"

            raise ValueError(
                f"Уберите номер БД из {name} и задайте его через {name.removesuffix('_URL')}_DB"
            )

        return value


class LogSettings(PyBaseSettings):
    LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "DEBUG"


class AuthSettings(PyBaseSettings):
    SECRET: str
    PASSWORD_VALIDATORS: list[str] = [
        "src.service.validators.password.MinLengthPasswordValidator",
        "src.service.validators.password.NumericPasswordValidator",
        "src.service.validators.password.CommonPasswordValidator",
    ]
    # Cookies
    COOKIE_NAME: str = "teampay_sid"
    COOKIE_MAX_AGE: int = SecondsTo.ONE_WEEK * 4
    COOKIE_DOMAIN: str = "localhost"
    COOKIE_SECURE: bool = True
    COOKIE_HTTPONLY: bool = True
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    # Session
    SESSION_LIFETIME: int = SecondsTo.ONE_WEEK * 6
    # JWT
    JWT_ALGORITHM: str = "HS256"
    JWT_AUDIENCE: list[str] = ["CleanTemplate:auth"]
    JWT_ACCESS_TOKEN_LIFETIME: int = SecondsTo.ONE_HOUR
    JWT_REFRESH_TOKEN_LIFETIME: int = SecondsTo.ONE_WEEK * 2
    TOKEN_ENCRYPTION_KEY: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    RESET_TOKEN_LIFETIME: int = SecondsTo.ONE_MINUTE * 15
    CONFIRM_TOKEN_LIFETIME: int = SecondsTo.ONE_HOUR
    CHANGE_TOKEN_LIFETIME: int = SecondsTo.ONE_HOUR

    model_config = get_model_config("AUTH_")


class CacheSettings(PyBaseSettings):
    DEFAULT_EXPIRE: int = SecondsTo.ONE_MINUTE


class TelegramSettings(PyBaseSettings):
    LOGGER_GROUP_ID: int
    LOGGER_REMOTE_URL: str
    LOGGER_REMOTE_API_TOKEN: str

    model_config = get_model_config("TG_")


class CORSSettings(PyBaseSettings):
    ALLOW_ORIGINS: list[str] = [
        "http://localhost",
        "https://localhost",
        "http://localhost:5500",
        "https://localhost:5500",
    ]


class BaseSettings(PyBaseSettings):
    DEBUG: bool = False
    ENV_STATE: Literal["DEVELOP", "PRODUCTION", "TEST"] | None

    PROJECT_NAME: str = "Clean Template"
    PROJECT_VERSION: str = "3.0"

    PROTOCOL: str
    DOMAIN: str

    BASE_DIR: Path = BASE_DIR
    MEDIA_URL: Path = Path("/media/")
    ABSOLUTE_MEDIA_ROOT: Path = BASE_DIR / "media/"

    SWAGGER: SwaggerSettings = SwaggerSettings()
    DB: DatabaseSettings = DatabaseSettings()
    REDIS: RedisSettings = RedisSettings()
    TASK: TaskSettings = TaskSettings()
    LOG: LogSettings = LogSettings()
    CORS: CORSSettings = CORSSettings()
    CACHE: CacheSettings = CacheSettings()
    TG: TelegramSettings = TelegramSettings()  # type: ignore
    EMAIL: EmailSettings = EmailSettings()  # type: ignore
    AUTH: AuthSettings = AuthSettings()  # type: ignore

    model_config = get_model_config("")
