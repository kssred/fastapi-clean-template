from datetime import timedelta
from functools import lru_cache

from src.core.config import settings
from src.service.auth.login import AuthService
from src.service.auth.password import Argon2PasswordHelper
from src.service.auth.passwords import PasswordService
from src.service.auth.policy import PasswordPolicy
from src.service.auth.service import UserService
from src.service.auth.strategy import DatabaseStrategy
from src.service.auth.verificator import EmailVerificationService
from src.service.secrets import get_token_generator
from src.service.tasks import taskiq_task_service
from src.utils.loading import import_string
from src.utils.uow import SQLAlchemyUoW


@lru_cache(maxsize=1)
def get_password_policy() -> PasswordPolicy:
    """Загрузить валидаторы и создать общий лимит вычислений для процесса"""

    return PasswordPolicy(
        Argon2PasswordHelper(),
        [import_string(name)() for name in settings.AUTH.PASSWORD_VALIDATORS],
        settings.AUTH.HASH_CONCURRENCY,
    )


def get_db_strategy() -> DatabaseStrategy:
    """Создать стратегию сессий PostgreSQL"""

    return DatabaseStrategy(
        SQLAlchemyUoW(), timedelta(seconds=settings.AUTH.SESSION_LIFETIME)
    )


def get_user_service() -> UserService:
    """Собрать сервис пользователей"""

    return UserService(SQLAlchemyUoW(), get_password_policy())


def get_auth_service() -> AuthService:
    """Собрать сервис входа"""

    return AuthService(get_user_service(), SQLAlchemyUoW(), get_password_policy())


def get_password_service() -> PasswordService:
    """Собрать сервис смены и восстановления пароля"""

    return PasswordService(
        SQLAlchemyUoW(),
        get_user_service(),
        get_password_policy(),
        taskiq_task_service,
        settings.AUTH.PASSWORD_RESET_URLS,
        timedelta(seconds=settings.AUTH.RESET_TOKEN_LIFETIME),
    )


def get_email_verification_service() -> EmailVerificationService:
    """Собрать сервис подтверждения адреса"""

    return EmailVerificationService(
        SQLAlchemyUoW(),
        get_token_generator(),
        taskiq_task_service,
        settings.AUTH.EMAIL_VERIFY_URLS,
        timedelta(seconds=settings.AUTH.CONFIRM_TOKEN_LIFETIME),
    )
