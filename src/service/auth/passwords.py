import secrets
from datetime import timedelta
from hashlib import sha256

from pydantic import HttpUrl

from src.core.types.user import UserProtocol
from src.schemas.user import UserPasswordChangeSchema
from src.service.parsers import URLParser
from src.service.renderers import template_renderer
from src.service.tasks import TaskServiceABC
from src.tasks import send_mail
from src.templates import TemplatePath
from src.utils.clock import Clock
from src.utils.repository.exceptions import NoResultFound
from src.utils.uow import UoWABC

from .exceptions import InvalidTokenError as AuthInvalidToken
from .exceptions import PasswordMatch, PasswordMismatch
from .links import allowed_frontend_url
from .policy import PasswordPolicy
from .service import UserService


class PasswordService:
    def __init__(
        self,
        uow: UoWABC,
        users: UserService,
        policy: PasswordPolicy,
        task_service: TaskServiceABC,
        urls: list[HttpUrl],
        lifetime: timedelta,
    ) -> None:
        """Подготовить смену и восстановление пароля"""

        self.uow = uow
        self.users = users
        self.policy = policy
        self.task_service = task_service
        self.urls = urls
        self.lifetime = lifetime

    async def change_password(
        self, user: UserProtocol, password_data: UserPasswordChangeSchema
    ) -> None:
        """Проверить текущий пароль, изменить его и погасить ссылку сброса"""

        old = self.policy.normalize(password_data.old_password)
        new = self.policy.normalize(password_data.new_password)
        if old == new:
            raise PasswordMatch(error_fields=["new_password"])

        verified, _ = await self.policy.verify(old, user.hashed_password)
        if not verified:
            raise PasswordMismatch(error_fields=["old_password"])

        hashed = await self.policy.hash(new)
        async with self.uow:
            await self.uow.password_resets.bulk_delete_by_filter(user_id=user.id)

            try:
                await self.uow.users.update_by_filters(
                    {"hashed_password": hashed},
                    id=user.id,
                    hashed_password=user.hashed_password,
                )
            except NoResultFound as exc:
                raise PasswordMismatch(error_fields=["old_password"]) from exc
            await self.uow.commit()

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
        :raises TaskEnqueueError: Не удалось поставить письмо в очередь
        """

        url = allowed_frontend_url(frontend_url, self.urls)
        user = await self.users.get_by_email(email)

        token = secrets.token_urlsafe(32)
        absolute_url = URLParser.add_query_params(
            url=url,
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
                        "expires_at": Clock.utc_now() + self.lifetime,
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

            new_password_hashed = await self.policy.hash(new_password)

            user = await self.uow.users.update(
                user_id, {"hashed_password": new_password_hashed}
            )

            await self.uow.user_sessions.bulk_delete_by_filter(user_id=user.id)

            await self.uow.commit()

        return user
