from typing import Literal

from fastapi import Response, status
from fastapi.security import APIKeyCookie

from src.core.config import settings
from src.typing import OpenAPIResponseType

from .base import TransportABC


class CookieTransport(TransportABC):
    def __init__(
        self,
        cookie_name: str | None = None,
        cookie_max_age: int | None = None,
        cookie_path: str = "/",
        cookie_domain: str | None = None,
        cookie_secure: bool = True,
        cookie_httponly: bool = True,
        cookie_samesite: Literal["lax", "strict", "none"] | None = None,
    ):
        self.cookie_name = cookie_name or settings.AUTH.COOKIE_NAME
        self.cookie_max_age = cookie_max_age or settings.AUTH.COOKIE_MAX_AGE
        self.cookie_path = cookie_path
        self.cookie_domain = cookie_domain or settings.AUTH.COOKIE_DOMAIN
        self.cookie_secure = cookie_secure or settings.AUTH.COOKIE_SECURE
        self.cookie_httponly = cookie_httponly or settings.AUTH.COOKIE_HTTPONLY
        self.cookie_samesite: Literal["lax", "strict", "none"] = (
            cookie_samesite or settings.AUTH.COOKIE_SAMESITE
        )

        self.scheme = APIKeyCookie(name=self.cookie_name, auto_error=False)

    async def get_login_response(
        self, token: str, refresh_token: str | None = None
    ) -> Response:
        response = Response(status_code=status.HTTP_204_NO_CONTENT)

        return self._set_login_cookie(response, token, refresh_token)

    async def get_logout_response(self) -> Response:
        response = Response(status_code=status.HTTP_204_NO_CONTENT)

        return self._set_logout_cookie(response)

    def _set_login_cookie(
        self, response: Response, token: str, refresh_token: str | None = None
    ) -> Response:
        response.set_cookie(
            key=self.cookie_name,
            value=token,
            max_age=self.cookie_max_age,
            path=self.cookie_path,
            domain=self.cookie_domain,
            secure=self.cookie_secure,
            httponly=self.cookie_httponly,
            samesite=self.cookie_samesite,
        )
        return response

    def _set_logout_cookie(self, response: Response) -> Response:
        response.delete_cookie(
            key=self.cookie_name,
            path=self.cookie_path,
            domain=self.cookie_domain,
            secure=self.cookie_secure,
            httponly=self.cookie_httponly,
            samesite=self.cookie_samesite,
        )
        return response

    @staticmethod
    def get_openapi_login_responses_success() -> OpenAPIResponseType:
        return {status.HTTP_204_NO_CONTENT: {"model": None}}

    @staticmethod
    def get_openapi_logout_responses_success() -> OpenAPIResponseType:
        return {status.HTTP_204_NO_CONTENT: {"model": None}}
