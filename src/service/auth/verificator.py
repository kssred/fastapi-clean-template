import secrets
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from pydantic import BaseModel, HttpUrl, ValidationError

from src.core.config import settings
from src.core.types.user import UserProtocol
from src.service.auth.exceptions import InvalidTokenError as AuthInvalidToken
from src.service.auth.exceptions import UserAlreadyVerified
from src.service.auth.mixins import UserHelperMixin
from src.service.auth.password import Argon2PasswordHelper, PasswordHelperABC
from src.service.parsers import URLParser
from src.service.renderers import template_renderer
from src.service.secrets import get_token_generator
from src.service.secrets.exceptions import InvalidToken
from src.service.tasks import TaskServiceABC, celery_task_service
from src.tasks import send_mail
from src.templates import TemplatePath
from src.utils.clock import Clock
from src.utils.repository.exceptions import NoResultFound
from src.utils.uow import SQLAlchemyUoW, UoWABC


class _EmailConfirmation(BaseModel):
    user_id: UUID
    email: str


class UserVerificator(UserHelperMixin):
    """Класс для работы с верификацией пользователей и рассылками для неё"""

    uow: UoWABC
    password_helper: PasswordHelperABC
    task_service: TaskServiceABC

    def __init__(
        self,
        uow: UoWABC | None = None,
        password_helper: PasswordHelperABC | None = None,
        task_service: TaskServiceABC = celery_task_service,
    ):
        self.uow = uow if uow else SQLAlchemyUoW()
        self.password_helper = (
            password_helper if password_helper else Argon2PasswordHelper()
        )
        self.token_generator = get_token_generator()
        self.task_service = task_service

    async def verify_email_request(
        self,
        user: UserProtocol,
        frontend_url: str | HttpUrl,
        template: TemplatePath = TemplatePath.EMAIL_EMAIL_VERIFY_TXT,
        fail_silently: bool = False,
    ) -> None:
        """
        Отправляет запрос на подтверждение почты

        :param user: Пользователь
        :param frontend_url: URL адрес frontend
        :param template: Шаблон письма с подтверждением адреса
        :param fail_silently: Не возбуждать ошибок при отправке
        :raises UserAlreadyVerified: Пользователь уже подтвердил свой email
        :raises MailServiceError: Ошибка отправки сообщения
        """

        if user.is_verified:
            raise UserAlreadyVerified

        confirmation = _EmailConfirmation(user_id=user.id, email=user.email)

        token = self.token_generator.make_token(
            confirmation.model_dump_json().encode(),
            purpose="CONFIRM",
            ttl=timedelta(seconds=settings.AUTH.CONFIRM_TOKEN_LIFETIME),
        )
        absolute_url = URLParser.add_query_params(
            url=str(frontend_url).rstrip("/"),
            params={"token": token},
        )

        body = template_renderer.render_template({"url": absolute_url}, template)

        await self.task_service.create_task(
            send_mail,
            subject="Подтверждение почты",
            body=body,
            recipients=[confirmation.email],
            fail_silently=fail_silently,
        )

    async def verify_email(self, token: str) -> UserProtocol:
        """
        Подтверждение почты пользователя

        :param token: Токен для подтверждения
        :raises AuthInvalidToken: Токен недействителен или адрес пользователя изменился
        :return: Обновленный пользователь
        """

        try:
            payload = self.token_generator.check_token(token, purpose="CONFIRM")
            confirmation = _EmailConfirmation.model_validate_json(payload)
        except (InvalidToken, ValidationError) as e:
            raise AuthInvalidToken("Невалидный токен подтверждения") from e

        async with self.uow:
            try:
                (updated_user,) = await self.uow.users.update_by_filters(
                    {"is_verified": True},
                    id=confirmation.user_id,
                    email=confirmation.email,
                )
            except NoResultFound as e:
                raise AuthInvalidToken("Невалидный токен подтверждения") from e

            await self.uow.commit()

        return updated_user

    async def reset_password_request(
        self,
        email: str,
        frontend_url: str | HttpUrl,
        fail_silently: bool = False,
    ) -> None:
        """
        Отправляет одноразовую ссылку для смены пароля на email пользователя

        :param email: Email пользователя
        :param frontend_url: URL адреса frontend
        :param fail_silently: Не возбуждать ошибок при отправке
        :raises UserNotExist: Такого пользователя не существует
        """

        user = await self.get_by_email(email)

        token = secrets.token_urlsafe(32)
        absolute_url = URLParser.add_query_params(
            url=str(frontend_url).rstrip("/"),
            params={"token": token},
        )

        body = template_renderer.render_template(
            {"url": absolute_url},
            TemplatePath.EMAIL_PASSWORD_RESET_TXT,
        )

        async with self.uow:
            await self.uow.password_resets.create_or_update(
                [
                    {
                        "user_id": user.id,
                        "token_hash": sha256(token.encode()).digest(),
                        "expires_at": Clock.utc_now()
                        + timedelta(seconds=settings.AUTH.RESET_TOKEN_LIFETIME),
                    }
                ],
                ["user_id"],
            )

            await self.uow.commit()

        await self.task_service.create_task(
            send_mail,
            subject="Восстановление пароля",
            body=body,
            recipients=[user.email],
            fail_silently=fail_silently,
        )

    async def reset_password(self, token: str, new_password: str) -> UserProtocol:
        """
        Проверяет токен и меняет пароль пользователя

        :param token: Токен для смены
        :param new_password: Новый пароль
        :raises UserNotExist: Такого пользователя не существует
        :raises InvalidPassword: Пароль не валидный
        :raises AuthInvalidToken: Невалидный токен смены
        :returns: Обновленный пользователь
        """

        async with self.uow:
            user_id = await self.uow.password_resets.consume(
                sha256(token.encode()).digest(), Clock.utc_now()
            )
            if user_id is None:
                raise AuthInvalidToken("Невалидный токен смены")

            user = await self.uow.users.get_by_id(user_id)

            await self.validate_password(new_password, user)

            new_password_hashed = self.password_helper.hash(new_password)

            user = await self.uow.users.update(
                user.id, {"hashed_password": new_password_hashed}
            )

            await self.uow.user_sessions.bulk_delete_by_filter(user_id=user.id)

            await self.uow.commit()

        return user


def get_user_verificator() -> UserVerificator:
    return UserVerificator()
