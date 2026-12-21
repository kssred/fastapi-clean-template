from abc import ABC
from collections.abc import AsyncGenerator
from logging import getLogger
from typing import Any
from uuid import UUID

from fastapi import Request

from src.core.types.user import UserProtocol
from src.schemas.user import (
    UserCreateSchema,
    UserPasswordChangeSchema,
    UserUpdateSchema,
)
from src.service.auth.exceptions import (
    AuthServiceError,
    PasswordMatch,
    PasswordMismatch,
    UserAlreadyExist,
    UserNotExist,
)
from src.service.auth.mixins import UserHelperMixin
from src.service.auth.password import Argon2PasswordHelper, PasswordHelperABC
from src.service.tasks import TaskServiceABC, celery_task_service
from src.utils.repository.exceptions import (
    IntegrityError,
    NoResultFound,
    RepositoryException,
)
from src.utils.uow import SQLAlchemyUoW, UoWABC

logger = getLogger(__name__)


class UserService(ABC, UserHelperMixin):
    """Сервис по работе с пользователями"""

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
        self.task_service = task_service

    async def create(
        self, data: UserCreateSchema, request: Request | None = None
    ) -> UserProtocol:
        """
        Создаёт пользователя в БД

        :param data: Данные для создания пользователя
        :param request: Опциональный FastAPI Request
        :raises UserAlreadyExist: пользователь уже зарегистрирован со схожими данными
        :raises UserNotVerified: пользователь не подтвержден
        :raises InvalidPasswordException: невалидный пароль
        :return: Созданный пользователь
        """

        data_dict = data.model_dump()
        email = data.email.lower()
        data_dict["email"] = email

        user_exists = await self.exists(email=email)
        if user_exists:
            raise UserAlreadyExist(error_fields=["email"])

        password: str = data_dict.pop("password")
        password = password.strip()
        data_dict["hashed_password"] = self.password_helper.hash(password)

        await self.validate_password(password, None)

        async with self.uow:
            try:
                created_user = await self.uow.users.create(data_dict)
            except IntegrityError as e:
                await self.uow.rollback()

                if await self.uow.users.exists(email=email):
                    raise UserAlreadyExist(error_fields=["email"]) from e

                raise AuthServiceError(e.reason) from e
            except RepositoryException as e:
                raise AuthServiceError(e.reason) from e

            await self.uow.commit()

        return created_user

    async def update(self, user_id: UUID, data: UserUpdateSchema) -> UserProtocol:
        """
        Обновляет данные о пользователе в БД

        :param user_id: Id пользователя
        :param data: Данные для изменения пользователя
        :raises UserAlreadyExist: Пользователь уже существует
        :raises AuthServiceError: Ошибка сервиса по работе с пользователями
        :return: Пользователь
        """

        data_dict = data.model_dump(exclude_unset=True)
        data_dict.pop("password", None)

        email = data_dict.get("email", None)
        if email:
            email = email.lower()
            data_dict["email"] = email

            user_exist = await self.exists(email=email, is_verified=True)
            if user_exist:
                raise UserAlreadyExist(error_fields=["email"])

            data_dict["is_verified"] = False

        async with self.uow:
            try:
                updated_user = await self.uow.users.update(user_id, data_dict)
            except IntegrityError as e:
                raise UserAlreadyExist(error_fields=e.error_fields)
            except RepositoryException as e:
                raise AuthServiceError(e.reason)

            await self.uow.commit()

        return updated_user

    async def authenticate(self, email: str, password: str) -> UserProtocol | None:
        """
        Аутентифицирует пользователя по его email/password, и возвращает его

        :param email: Email адрес пользователя
        :param password: Пароль пользователя
        :return: Пользователь
        """

        password = password.strip()
        if not password:
            return None

        try:
            user = await self.get_by_email(email)
        except UserNotExist:
            # Запуск хеширования, чтобы избежать timing-атаки
            self.password_helper.hash(password)
            return None

        verified, updated_password_hash = self.password_helper.verify_and_update(
            password, user.hashed_password
        )
        if not verified:
            return None

        if updated_password_hash is not None:
            async with self.uow:
                await self.uow.users.update(
                    user.id, {"hashed_password": updated_password_hash}
                )

                await self.uow.commit()

        return user

    async def change_password(
        self, user: UserProtocol, password_data: UserPasswordChangeSchema
    ) -> UserProtocol:
        """
        Меняет пароль пользователя

        :param user: Пользователь
        :param password_data: Данные о пароле
        :raises PasswordMismatch: Старый пароль не совпадает
        :raises PasswordMatch: Новый и старый пароль одинаковы
        :return: Обновлённый пользователь
        """

        password_dict = password_data.model_dump()
        old_password = password_dict.pop("old_password")
        new_password = password_dict.pop("new_password")

        if old_password == new_password:
            raise PasswordMatch(error_fields=["new_password"])

        is_matched, _ = self.password_helper.verify_and_update(
            old_password, user.hashed_password
        )
        if not is_matched:
            raise PasswordMismatch(error_fields=["old_password"])

        await self.validate_password(new_password, user)

        new_password_hashed = self.password_helper.hash(new_password)
        async with self.uow:
            await self.uow.password_resets.bulk_delete_by_filter(user_id=user.id)

            try:
                (updated_user,) = await self.uow.users.update_by_filters(
                    {"hashed_password": new_password_hashed},
                    id=user.id,
                    hashed_password=user.hashed_password,
                )
            except NoResultFound as e:
                raise PasswordMismatch(error_fields=["old_password"]) from e

            await self.uow.commit()

        return updated_user


async def get_user_service() -> AsyncGenerator[UserService, Any]:
    yield UserService()
