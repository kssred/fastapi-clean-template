import asyncio
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import (
    BaseHTTPMiddleware,
    RequestResponseEndpoint,
)

from src.logs.context import request_id_var
from src.logs.logger import get_logger

logger = get_logger(__name__)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = uuid4().hex
        context_token = request_id_var.set(request_id)

        request.state.request_id = request_id

        url = request.url.path
        started = perf_counter()
        status_code: int | None = None
        outcome = "completed"

        try:
            logger.info("Обработка запроса", method=request.method, url=url)

            response = await call_next(request)

            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id

            logger.info(
                "Запрос успешно обработан",
                method=request.method,
                url=url,
                status_code=status_code,
                outcome=outcome,
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )

            return response

        except asyncio.CancelledError:
            outcome = "cancelled"
            raise

        except Exception:
            outcome = "failed"
            logger.exception("Ошибка запроса", method=request.method, url=url)
            raise

        finally:
            request_id_var.reset(context_token)
