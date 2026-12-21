from celery import shared_task

from src.utils.asyncio import run_async
from src.utils.clock import Clock
from src.utils.uow import SQLAlchemyUoW


async def _delete_expired_sessions() -> None:
    """Удалить сессии, истёкшие к текущему времени UTC, и зафиксировать транзакцию"""
    async with SQLAlchemyUoW() as uow:
        await uow.user_sessions.delete_expired(Clock.utc_now())
        await uow.commit()


@shared_task(ignore_result=True)
def delete_expired_sessions() -> None:
    """Выполнить периодическую очистку просроченных пользовательских сессий"""
    run_async(_delete_expired_sessions())
