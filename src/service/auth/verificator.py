from datetime import timedelta
from uuid import UUID

from pydantic import BaseModel, HttpUrl, ValidationError

from src.core.types.user import UserProtocol
from src.service.auth.exceptions import InvalidTokenError as AuthInvalidToken
from src.service.auth.exceptions import UserAlreadyVerified
from src.service.auth.links import allowed_frontend_url
from src.service.parsers import URLParser
from src.service.renderers import template_renderer
from src.service.secrets import TokenGenerator
from src.service.secrets.exceptions import InvalidToken
from src.service.tasks import TaskServiceABC
from src.tasks import send_mail
from src.templates import TemplatePath
from src.utils.repository.exceptions import NoResultFound
from src.utils.uow import UoWABC


class _EmailConfirmation(BaseModel):
    user_id: UUID
    email: str


class EmailVerificationService:
    def __init__(
        self,
        uow: UoWABC,
        token_generator: TokenGenerator,
        task_service: TaskServiceABC,
        urls: list[HttpUrl],
        lifetime: timedelta,
    ) -> None:
        """Подготовить подтверждение адреса электронной почты"""

        self.uow = uow
        self.token_generator = token_generator
        self.task_service = task_service
        self.urls = urls
        self.lifetime = lifetime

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
        :raises TaskEnqueueError: Не удалось поставить письмо в очередь
        """

        url = allowed_frontend_url(frontend_url, self.urls)
        if user.is_verified:
            raise UserAlreadyVerified

        confirmation = _EmailConfirmation(user_id=user.id, email=user.email)

        token = self.token_generator.make_token(
            confirmation.model_dump_json().encode(),
            purpose="CONFIRM",
            ttl=self.lifetime,
        )
        absolute_url = URLParser.add_query_params(
            url=url,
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
