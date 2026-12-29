from src.core.taskiq import broker
from src.utils.clock import Clock
from src.utils.uow import SQLAlchemyUoW


@broker.task("delete-expired-sessions")
async def delete_expired_sessions() -> dict[str, int]:
    """Удалить сессии, истёкшие к текущему времени UTC"""

    async with SQLAlchemyUoW() as uow:
        expired_count = await uow.user_sessions.delete_expired(Clock.utc_now())

        await uow.commit()

    return {"expired_count": expired_count}
