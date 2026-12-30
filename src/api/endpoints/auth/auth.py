from typing import cast

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import APIKeyCookie
from fastapi.security.oauth2 import OAuth2PasswordRequestForm

from src.api.dependencies import AuthServiceDependency, UserServiceDependency
from src.api.openapi.auth.auth import (
    LOGIN_POST_RESPONSES,
    REGISTER_POST_RESPONSES,
)
from src.api.providers import get_db_strategy
from src.api.security.config import cookie_db_backend, cookie_transport
from src.schemas.user import UserCreateSchema, UserReadSchema
from src.service.auth.strategy import DatabaseStrategy, StrategyABC

router = APIRouter()

backend = cookie_db_backend

login_post_responses = {
    **LOGIN_POST_RESPONSES,
    **backend.transport.get_openapi_login_responses_success(),
}


@router.post(
    "/register",
    response_model=UserReadSchema,
    summary="Регистрация пользователя",
    operation_id="auth:register_user",
    responses=REGISTER_POST_RESPONSES,
)
async def register_user(
    user_service: UserServiceDependency,
    data: UserCreateSchema,
):
    """Зарегистрировать пользователя"""

    return await user_service.create(data)


@router.post(
    "/login",
    summary="Вход пользователя",
    operation_id="auth:login_user",
    responses=login_post_responses,
)
async def login(
    request: Request,
    auth_service: AuthServiceDependency,
    credentials: OAuth2PasswordRequestForm = Depends(),
    strategy: StrategyABC = Depends(backend.get_strategy),
):
    """Выдать токен и передать его через настроенный транспорт"""

    access, refresh = await auth_service.login(
        credentials.username,
        credentials.password,
        strategy,
        request.headers.get("user-agent"),
    )
    return await backend.transport.get_login_response(access, refresh)


@router.get(
    "/logout",
    summary="Выход",
    operation_id="auth:logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def logout(
    token: str | None = Depends(cast(APIKeyCookie, cookie_transport.scheme)),
    strategy: DatabaseStrategy = Depends(get_db_strategy),
):
    """Отозвать сессию и удалить cookie текущего браузера"""

    if token:
        await strategy.revoke_session(token)

    return await cookie_transport.get_logout_response()
