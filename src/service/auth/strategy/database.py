import secrets
from datetime import timedelta
from hashlib import sha256

from src.core.types.user import UserProtocol
from src.utils.clock import Clock
from src.utils.regex import parse_user_agent
from src.utils.uow import UoWABC

from .base import StrategyABC

SESSION_ACTIVITY_INTERVAL = timedelta(minutes=5)


class DatabaseStrategy(StrategyABC):
    def __init__(self, uow: UoWABC, lifetime: timedelta) -> None:
        """Подготовить стратегию с заданным сроком действия сессий"""

        self.uow = uow
        self.lifetime = lifetime

    async def read_token(self, token: str | None, refresh: bool) -> dict | None:
        """Получить пользователя действующей сессии и обновить время активности"""

        if not token:
            return

        hash = sha256(token.encode()).digest()
        now = Clock.utc_now()

        async with self.uow:
            session = await self.uow.user_sessions.get_or_none(hash=hash)

            if session is None or session.expired_at <= now:
                return None

            if (now - session.last_activity_at) >= SESSION_ACTIVITY_INTERVAL:
                await self.uow.user_sessions.update(
                    session.id, {"last_activity_at": now}
                )
                await self.uow.commit()

        return {"sub": str(session.user_id)}

    async def write_token(self, user: UserProtocol, **kwargs) -> tuple[str, str | None]:
        """Создать или обновить сессию для текущего User-Agent"""

        token = secrets.token_urlsafe(32)
        hash = sha256(token.encode()).digest()

        user_agent = parse_user_agent(kwargs.get("user_agent"))

        data = {
            "user_id": user.id,
            "hash": hash,
            "user_agent": user_agent,
            "expired_at": Clock.utc_now() + self.lifetime,
        }

        async with self.uow:
            await self.uow.user_sessions.create_or_update(
                [data], ["user_id", "user_agent"]
            )
            await self.uow.commit()

        return token, None

    async def destroy_token(self, token: str, user: UserProtocol) -> None:
        """Отозвать сессию через общий интерфейс стратегий"""

        await self.revoke_session(token)

    async def revoke_session(self, token: str) -> None:
        """
        Удалить пользовательскую сессию по хешу её токена

        :param token: Токен сессии из cookie
        """
        hash = sha256(token.encode()).digest()

        async with self.uow:
            await self.uow.user_sessions.bulk_delete_by_filter(hash=hash)
            await self.uow.commit()
