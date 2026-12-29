from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete

from src.core.types.user import (
    PasswordResetRequestProtocol,
    UserProtocol,
    UserSessionProtocol,
)
from src.models.user import PasswordResetRequestModel, UserModel, UserSessionModel
from src.utils.repository import RepositoryABC, SQLAlchemyRepository


class IUserRepository[ID](RepositoryABC[UserProtocol, ID]):
    pass


class UserRepository(IUserRepository[UUID], SQLAlchemyRepository[UserProtocol, UUID]):
    model = UserModel


class IUserSessionRepository[ID](RepositoryABC[UserSessionProtocol, ID]):
    @abstractmethod
    async def delete_expired(self, cutoff: datetime) -> int:
        """
        Удалить сессии, срок действия которых истёк к указанному моменту

        :param cutoff: Время UTC без часового пояса. Сессии с expired_at <= cutoff удаляются
        """

        raise NotImplementedError()


class UserSessionRepository(
    IUserSessionRepository[UUID], SQLAlchemyRepository[UserSessionProtocol, UUID]
):
    model = UserSessionModel

    async def delete_expired(self, cutoff: datetime) -> int:
        usm = UserSessionModel

        result = (
            await self.session.execute(
                delete(usm).where(usm.expired_at <= cutoff).returning(usm.id)
            )
        ).all()

        return len(result)


class IPasswordResetRequestRepository[ID](
    RepositoryABC[PasswordResetRequestProtocol, ID]
):
    @abstractmethod
    async def consume(self, token_hash: bytes, now: datetime) -> UUID | None:
        """
        Погасить действующий запрос сброса пароля в текущей транзакции

        :param token_hash: Хеш токена из ссылки восстановления
        :param now: Текущее время UTC без часового пояса
        :return: ID пользователя или None, если действующий запрос не найден
        """

        raise NotImplementedError()


class PasswordResetRequestRepository(
    IPasswordResetRequestRepository[UUID],
    SQLAlchemyRepository[PasswordResetRequestProtocol, UUID],
):
    model = PasswordResetRequestModel
    id_field_name = "user_id"

    async def consume(self, token_hash: bytes, now: datetime) -> UUID | None:
        model = PasswordResetRequestModel

        stmt = (
            delete(model)
            .where(model.token_hash == token_hash, model.expires_at > now)
            .returning(model.user_id)
        )

        return (await self.session.execute(stmt)).scalar_one_or_none()
