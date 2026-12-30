import asyncio
from collections.abc import Awaitable, Callable
from typing import Any


class SingleFlight:
    """Объединить одновременные вычисления одного ключа в процессе"""

    def __init__(self) -> None:
        """Подготовить реестр активных вычислений"""

        self._pending: dict[tuple[str, bool], asyncio.Future[Any]] = {}

    async def run[T](
        self, key: str, refresh: bool, loader: Callable[[], Awaitable[T]]
    ) -> T:
        """
        Выполнить функцию один раз и передать результат ожидающим

        :param key: Ключ с учётом версии группы
        :param refresh: Отделить принудительное обновление от обычного чтения
        :param loader: Вычисление в контексте первого запроса
        :return: Общий результат вычисления
        """

        identity = (key, refresh)
        while (pending := self._pending.get(identity)) is not None:
            try:
                return await asyncio.shield(pending)
            except asyncio.CancelledError:
                task = asyncio.current_task()
                if task is None or task.cancelling():
                    raise
                # Владелец отменён. Следующий запрос использует собственные зависимости.

        future = asyncio.get_running_loop().create_future()
        self._pending[identity] = future

        try:
            result = await loader()
        except asyncio.CancelledError:
            future.cancel()
            raise
        except Exception as exc:
            future.set_exception(exc)
            future.exception()  # Ошибка обработана и при отсутствии ожидающих.
            raise
        else:
            future.set_result(result)
            return result
        finally:
            if self._pending.get(identity) is future:
                self._pending.pop(identity)

    def forget(self, key: str) -> None:
        """Отделить новые запросы от вычислений, начатых до изменения записи"""

        for refresh in (False, True):
            self._pending.pop((key, refresh), None)
