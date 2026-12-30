import os
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, HttpUrl, ValidationInfo, field_validator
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
    # Navigation
    deepLinking: bool = Field(default=True)
    filter: bool | str = Field(default=True)
    docExpansion: Literal["none", "list", "full"] = Field(default="list")

    # Operations
    displayOperationId: bool = Field(default=True)
    displayRequestDuration: bool = Field(default=True)
    tryItOutEnabled: bool = Field(default=True)
    operationsSorter: Literal["alpha", "method"] | None = Field(default="alpha")
    tagsSorter: Literal["alpha"] | None = Field(default="alpha")
    # Authorization
    persistAuthorization: bool = Field(default=True)
    # Models
    defaultModelsExpandDepth: int = Field(default=-1, ge=-1)
    defaultModelExpandDepth: int = Field(default=2, ge=0)
    defaultModelRendering: Literal["example", "model"] = Field(default="example")

    # Requests
    requestSnippetsEnabled: bool = Field(default=True)

    # Extensions
    showCommonExtensions: bool = Field(default=True)
    showExtensions: bool = Field(default=False)

    # Validation
    validatorUrl: str | None = Field(default=None)

    # Syntax highlighting
    syntaxHighlight: dict[str, str | bool] = Field(
        default_factory=lambda: {
            "activated": True,
            "theme": "agate",
        }
    )


class EmailSettings(PyBaseSettings):
    FROM_EMAIL: str = Field(default="Clean Template <clean@template.com>")
    HOST: str | None = Field(default=None)
    PORT: str | None = Field(default=None)
    USERNAME: str | None = Field(default=None)
    PASSWORD: str | None = Field(default=None)
    BACKEND: str = Field(default="src.service.mail.EmailConsoleBackend")
    TIMEOUT: int | None = Field(default=30)
    USE_TLS: bool | None = Field(default=None)
    USE_SSL: bool | None = Field(default=None)
    SSL_KEYFILE: str | None = Field(default=None)
    SSL_CERTFILE: str | None = Field(default=None)

    model_config = get_model_config("SMTP_")


class DatabaseSettings(PyBaseSettings):
    HOST: str = Field(default="localhost")
    PORT: str = Field(default="5432")
    NAME: str = Field(default="postgres")
    USERNAME: str = Field(default="postgres")
    PASSWORD: str = Field(default="postgres")

    @property
    def URL(self):
        return f"postgresql+asyncpg://{self.USERNAME}:{self.PASSWORD}@{self.HOST}:{self.PORT}/{self.NAME}"

    model_config = get_model_config("DB_")


class RedisSettings(PyBaseSettings):
    HOST: str = Field(default="localhost")
    PORT: int = Field(default=6379)
    CACHE_DB: int = Field(default=3)
    DATA_DB: int = Field(default=4)
    BACKEND: str | None = Field(default=None)

    @property
    def URL(self):
        return f"redis://{self.HOST}:{self.PORT}"

    model_config = get_model_config("REDIS_")


class TaskSettings(PyBaseSettings):
    BROKER_DB: int = Field(default=1)
    BROKER_URL: str | None = Field(default=None)

    RESULT_BACKEND_URL: str | None = Field(default=None)
    RESULT_BACKEND_DB: int = Field(default=2)
    RESULT_TTL: int = Field(default=SecondsTo.ONE_HOUR * 24)

    ENQUEUE_TIMEOUT: float = Field(default=SecondsTo.ONE_SECOND * 3)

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
    LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="DEBUG"
    )


class AuthSettings(PyBaseSettings):
    SECRET: str
    PASSWORD_RESET_URLS: list[HttpUrl] = Field(default_factory=list)
    EMAIL_VERIFY_URLS: list[HttpUrl] = Field(default_factory=list)
    HASH_CONCURRENCY: int = Field(default=2, gt=0)
    PASSWORD_VALIDATORS: list[str] = Field(
        default_factory=lambda: [
            "src.service.validators.password.MinLengthPasswordValidator",
            "src.service.validators.password.NumericPasswordValidator",
            "src.service.validators.password.CommonPasswordValidator",
        ]
    )
    # Cookies
    COOKIE_NAME: str = Field(default="teampay_sid")
    COOKIE_MAX_AGE: int = Field(default=SecondsTo.ONE_WEEK * 4)
    COOKIE_DOMAIN: str = Field(default="localhost")
    COOKIE_SECURE: bool = Field(default=True)
    COOKIE_HTTPONLY: bool = Field(default=True)
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = Field(default="lax")
    # Session
    SESSION_LIFETIME: int = Field(default=SecondsTo.ONE_WEEK * 6)
    # JWT
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_AUDIENCE: list[str] = Field(default_factory=lambda: ["CleanTemplate:auth"])
    JWT_ACCESS_TOKEN_LIFETIME: int = Field(default=SecondsTo.ONE_HOUR)
    JWT_REFRESH_TOKEN_LIFETIME: int = Field(default=SecondsTo.ONE_WEEK * 2)
    TOKEN_ENCRYPTION_KEY: str = Field(..., pattern=r"^[0-9a-fA-F]{64}$")
    RESET_TOKEN_LIFETIME: int = Field(default=SecondsTo.ONE_MINUTE * 15)
    CONFIRM_TOKEN_LIFETIME: int = Field(default=SecondsTo.ONE_HOUR)
    CHANGE_TOKEN_LIFETIME: int = Field(default=SecondsTo.ONE_HOUR)

    model_config = get_model_config("AUTH_")


class CacheSettings(PyBaseSettings):
    ENABLED: bool = Field(default=True)
    BACKEND: Literal["redis", "sqlite", "inmemory"] = Field(default="redis")
    CLEANUP_INTERVAL: int = Field(default=SecondsTo.ONE_MINUTE, gt=0)
    PREFIX: str = Field(default="cache", min_length=1)
    DEFAULT_EXPIRE: int = Field(default=SecondsTo.ONE_MINUTE, gt=0)
    # InMemory
    MEMORY_MAX_SIZE: int = Field(default=10_000, gt=0)
    # SQLite
    SQLITE_PATH: Path = Field(default=BASE_DIR / ".cache/cache.sqlite3")
    SQLITE_MAX_SIZE: int = Field(default=100_000, gt=0)
    SQLITE_BUSY_TIMEOUT: int = Field(default=1_000, ge=0)
    # Locks
    LOCK_TIMEOUT: int = Field(default=SecondsTo.ONE_SECOND * 30, gt=0)
    LOCK_WAIT_TIMEOUT: int = Field(default=SecondsTo.ONE_SECOND * 35, ge=0)

    model_config = get_model_config("CACHE_")


class TelegramSettings(PyBaseSettings):
    LOGGER_GROUP_ID: int
    LOGGER_REMOTE_URL: str
    LOGGER_REMOTE_API_TOKEN: str

    model_config = get_model_config("TG_")


class CORSSettings(PyBaseSettings):
    ALLOW_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost",
            "https://localhost",
            "http://localhost:5500",
            "https://localhost:5500",
        ]
    )


class BaseSettings(PyBaseSettings):
    DEBUG: bool = Field(default=False)
    ENV_STATE: Literal["DEVELOP", "PRODUCTION", "TEST"] | None

    PROJECT_NAME: str = Field(default="Clean Template")
    PROJECT_VERSION: str = Field(default="3.0")

    PROTOCOL: str
    DOMAIN: str

    BASE_DIR: Path = Field(default=BASE_DIR)
    MEDIA_URL: Path = Field(default=Path("/media/"))
    ABSOLUTE_MEDIA_ROOT: Path = Field(default_factory=lambda: BASE_DIR / "media/")

    SWAGGER: SwaggerSettings = Field(default_factory=SwaggerSettings)
    DB: DatabaseSettings = Field(default_factory=DatabaseSettings)
    REDIS: RedisSettings = Field(default_factory=RedisSettings)
    TASK: TaskSettings = Field(default_factory=TaskSettings)
    LOG: LogSettings = Field(default_factory=LogSettings)
    CORS: CORSSettings = Field(default_factory=CORSSettings)
    CACHE: CacheSettings = Field(default_factory=CacheSettings)
    TG: TelegramSettings = Field(
        default_factory=TelegramSettings,  # pyright: ignore[reportArgumentType]
    )
    EMAIL: EmailSettings = Field(default_factory=EmailSettings)
    AUTH: AuthSettings = Field(
        default_factory=AuthSettings,  # pyright: ignore[reportArgumentType]
    )

    model_config = get_model_config("")
