from fastapi.security import OAuth2PasswordBearer
from starlette import status
from starlette.responses import JSONResponse, Response

from src.schemas.base import BaseSchema
from src.typing import OpenAPIResponseType

from .base import TransportABC, TransportLogoutNotSupportedError


class BearerResponse(BaseSchema):
    access_token: str
    token_type: str


class BearerTransport(TransportABC):
    def __init__(self, token_url: str):
        self.scheme = OAuth2PasswordBearer(token_url, auto_error=True)

    async def get_login_response(
        self, token: str, refresh_token: str | None = None
    ) -> Response:
        bearer_response = BearerResponse(access_token=token, token_type="bearer")
        return JSONResponse(bearer_response.model_dump())

    async def get_logout_response(self) -> Response:
        raise TransportLogoutNotSupportedError

    @staticmethod
    def get_openapi_login_responses_success() -> OpenAPIResponseType:
        return {
            status.HTTP_200_OK: {
                "model": BearerResponse,
                "content": {
                    "application/json": {
                        "example": {
                            "access_token": "TOKEN",
                            "token_type": "bearer",
                        }
                    }
                },
            }
        }

    @staticmethod
    def get_openapi_logout_responses_success() -> OpenAPIResponseType:
        return {}
