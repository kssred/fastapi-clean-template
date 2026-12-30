from fastapi import APIRouter, status

from src.api.dependencies import (
    CurrentUserDependency,
    PasswordServiceDependency,
)
from src.api.openapi.auth.password import (
    PATCH_PASSWORD_RESET_RESPONSES,
    POST_PASSWORD_RESET_RESPONSES,
    PUT_PASSWORD_CHANGE_RESPONSES,
)
from src.schemas.user import (
    UserPasswordChangeSchema,
    UserPasswordResetRequestSchema,
    UserPasswordResetSchema,
)

router = APIRouter()


@router.put(
    "/change",
    summary="Сменить пароль",
    operation_id="auth:change_password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=PUT_PASSWORD_CHANGE_RESPONSES,
)
async def change_password(
    data: UserPasswordChangeSchema,
    user: CurrentUserDependency,
    password_service: PasswordServiceDependency,
):
    """Изменить пароль текущего пользователя"""

    await password_service.change_password(user, data)


@router.post(
    "/reset",
    summary="Отправить ссылку для восстановления пароля на email",
    operation_id="auth:reset_password_request",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=POST_PASSWORD_RESET_RESPONSES,
)
async def reset_password_request(
    data: UserPasswordResetRequestSchema,
    password_service: PasswordServiceDependency,
):
    """Запросить письмо для восстановления пароля"""

    await password_service.reset_password_request(data.email, data.frontend_url)


@router.patch(
    "/reset",
    summary="Восстановить пароль",
    operation_id="auth:reset_password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=PATCH_PASSWORD_RESET_RESPONSES,
)
async def reset_password(
    token: str,
    data: UserPasswordResetSchema,
    password_service: PasswordServiceDependency,
):
    """Восстановить пароль по одноразовой ссылке"""

    await password_service.reset_password(token, data.password)
