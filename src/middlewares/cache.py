from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from src.service.cache.context import CacheMode, cache_mode_var


class CacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """Установить режим кеширования на время обработки запроса"""

        token = cache_mode_var.set(self._get_cache_mode(request))

        try:
            return await call_next(request)
        finally:
            cache_mode_var.reset(token)

    @staticmethod
    def _get_cache_mode(request: Request) -> CacheMode:
        """
        Определить режим кеширования по заголовкам запроса

        :param request: Входящий HTTP-запрос
        :return: Режим кеширования для всех вложенных вызовов
        """

        directives = {
            directive.partition("=")[0].strip().lower()
            for header in request.headers.getlist("cache-control")
            for directive in header.split(",")
        }

        if "no-store" in directives:
            return CacheMode.BYPASS

        if (
            "no-cache" in directives
            or request.headers.get("no-cache", "").strip().lower() == "true"
        ):
            return CacheMode.REFRESH

        return CacheMode.DEFAULT
