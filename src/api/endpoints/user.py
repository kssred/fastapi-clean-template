from fastapi import APIRouter

from src.api.dependencies import CurrentUserDependency, UserServiceDependency
from src.api.openapi.user import ME_GET_RESPONSES, ME_PATCH_RESPONSES
from src.schemas.user import UserReadSchema, UserUpdateSchema

router = APIRouter()


@router.get(
    "/me",
    response_model=UserReadSchema,
    summary="Информация о пользователе",
    operation_id="auth:get_current_user",
    responses=ME_GET_RESPONSES,
)
async def get_user(user: CurrentUserDependency):
    return user


@router.patch(
    "/me",
    response_model=UserReadSchema,
    summary="Изменить информацию о пользователе",
    operation_id="auth:update_current_user",
    responses=ME_PATCH_RESPONSES,
)
async def update_user(
    user_service: UserServiceDependency,
    user: CurrentUserDependency,
    user_data: UserUpdateSchema,
):
    """Обновить профиль текущего пользователя"""

    return await user_service.update(user.id, user_data)
