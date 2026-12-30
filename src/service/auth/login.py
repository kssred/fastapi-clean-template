from src.core.types.user import UserProtocol
from src.service.auth.exceptions import InvalidCredentials, UserNotExist
from src.service.auth.policy import PasswordPolicy
from src.service.auth.service import UserService
from src.service.auth.strategy import StrategyABC
from src.utils.uow import UoWABC


class AuthService:
    def __init__(self, users: UserService, uow: UoWABC, policy: PasswordPolicy) -> None:
        """Подготовить проверку учётных данных"""

        self.users = users
        self.uow = uow
        self.policy = policy

    async def authenticate(self, email: str, password: str) -> UserProtocol:
        """Проверить учётные данные перед выдачей токена"""

        password = self.policy.normalize(password)
        if not password:
            raise InvalidCredentials

        try:
            user = await self.users.get_by_email(email)
        except UserNotExist as exc:
            await self.policy.dummy_hash(password)
            raise InvalidCredentials from exc

        verified, updated_hash = await self.policy.verify(
            password, user.hashed_password
        )
        if not verified:
            raise InvalidCredentials

        if updated_hash is not None:
            async with self.uow:
                await self.uow.users.update(user.id, {"hashed_password": updated_hash})
                await self.uow.commit()

        return user

    async def login(
        self, email: str, password: str, strategy: StrategyABC, user_agent: str | None
    ) -> tuple[str, str | None]:
        """Выдать токены по указанной стратегии после проверки учётных данных"""

        user = await self.authenticate(email, password)

        return await strategy.write_token(user, user_agent=user_agent)
