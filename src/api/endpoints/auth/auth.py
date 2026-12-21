from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import APIKeyCookie
from fastapi.security.oauth2 import OAuth2PasswordRequestForm

from src.api.dependencies import UserServiceDependency
from src.api.error import AuthErrorCode, UserErrorCode
from src.api.openapi.auth.auth import (
    LOGIN_POST_RESPONSES,
    REFRESH_GET_RESPONSES,
    REGISTER_POST_RESPONSES,
)
from src.schemas.user import UserCreateSchema, UserReadSchema
from src.service.auth.config import cookie_db_backend, cookie_transport, get_db_strategy
from src.service.auth.exceptions import InvalidPassword, UserAlreadyExist
from src.service.auth.strategy import DatabaseStrategy, StrategyABC
from src.utils.shortcuts import get_http_error_detail

router = APIRouter()

backend = cookie_db_backend

login_post_responses = {
    **LOGIN_POST_RESPONSES,
    **backend.transport.get_openapi_login_responses_success(),
}
refresh_get_responses = {
    **REFRESH_GET_RESPONSES,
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
    try:
        return await user_service.create(data)
    except InvalidPassword as e:
        status_code = status.HTTP_400_BAD_REQUEST
        error_code = AuthErrorCode.INVALID_PASSWORD
        reason = e.reason
        error_fields = ["password1"]
    except UserAlreadyExist as e:
        status_code = status.HTTP_409_CONFLICT
        error_code = UserErrorCode.USER_ALREADY_EXIST
        reason = e.reason
        error_fields = e.error_fields

    raise HTTPException(
        status_code=status_code,
        detail=get_http_error_detail(
            code=error_code,
            reason=reason,
            error_fields=error_fields,
        ),
    )


@router.post(
    "/login",
    summary="Вход пользователя",
    operation_id="auth:login_user",
    responses=login_post_responses,
)
async def login(
    request: Request,
    user_service: UserServiceDependency,
    credentials: OAuth2PasswordRequestForm = Depends(),
    strategy: StrategyABC = Depends(backend.get_strategy),
):
    user = await user_service.authenticate(credentials.username, credentials.password)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=get_http_error_detail(
                code=AuthErrorCode.BAD_CREDENTIALS,
                reason="Указан неверный email или пароль",
            ),
        )

    access_token, _ = await strategy.write_token(
        user, user_agent=request.headers.get("user-agent")
    )
    response = await backend.transport.get_login_response(access_token, None)

    return response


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
    if token:
        await strategy.revoke_session(token)

    return await cookie_transport.get_logout_response()
