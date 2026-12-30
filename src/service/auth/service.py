from uuid import UUID

from src.core.types.user import UserProtocol
from src.schemas.user import UserCreateSchema, UserUpdateSchema
from src.service.auth.exceptions import (
    InvalidPassword,
    InvalidRegistrationPassword,
    UserAlreadyExist,
    UserNotExist,
)
from src.service.auth.policy import PasswordPolicy
from src.utils.repository.exceptions import IntegrityError, NoResultFound
from src.utils.uow import UoWABC


class UserService:
    def __init__(self, uow: UoWABC, policy: PasswordPolicy) -> None:
        """Подготовить сервис регистрации и изменения профиля"""

        self.uow = uow
        self.policy = policy

    async def get_by_id(self, id_: UUID) -> UserProtocol:
        """Получить пользователя по идентификатору"""

        async with self.uow:
            try:
                user = await self.uow.users.get_by_id(id_)
            except NoResultFound as exc:
                raise UserNotExist from exc

        return user

    async def get_by_email(self, email: str) -> UserProtocol:
        """Получить пользователя по нормализованному адресу"""

        async with self.uow:
            try:
                user = await self.uow.users.get(email=email.lower())
            except NoResultFound as exc:
                raise UserNotExist from exc

        return user

    async def create(self, data: UserCreateSchema) -> UserProtocol:
        """Зарегистрировать пользователя с уникальным адресом почты"""

        email = data.email.lower()
        try:
            hashed_password = await self.policy.hash(data.password)
        except InvalidPassword as exc:
            raise InvalidRegistrationPassword(exc.reason) from exc

        async with self.uow:
            try:
                user = await self.uow.users.create(
                    {"email": email, "hashed_password": hashed_password}
                )
            except IntegrityError as exc:
                if await self.uow.users.exists(email=email):
                    raise UserAlreadyExist(error_fields=["email"]) from exc

                raise

            await self.uow.commit()

        return user

    async def update(self, user_id: UUID, data: UserUpdateSchema) -> UserProtocol:
        """При смене адреса сбросить подтверждение и отозвать ссылку восстановления"""

        email = data.email.lower()

        async with self.uow:
            try:
                user = await self.uow.users.get_by_id(user_id)
                if user.email.lower() == email:
                    return user

                updated_user = await self.uow.users.update(
                    user_id, {"email": email, "is_verified": False}
                )
            except NoResultFound as exc:
                raise UserNotExist from exc

            except IntegrityError as exc:
                if await self.uow.users.exists(email=email):
                    raise UserAlreadyExist(error_fields=["email"]) from exc

                raise

            await self.uow.password_resets.bulk_delete_by_filter(user_id=user_id)

            await self.uow.commit()

        return updated_user
