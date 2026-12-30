from fastapi import APIRouter, status

from src.api.dependencies import CurrentUserDependency, EmailVerificationDependency
from src.api.openapi.auth.email import (
    GET_EMAIL_VERIFY_RESPONSES,
    POST_EMAIL_VERIFY_RESPONSES,
)
from src.schemas.user import UserEmailVerifyRequestSchema, UserReadSchema

router = APIRouter()


@router.post(
    "/verify",
    summary="Отправить ссылку для подтверждения email",
    operation_id="auth:verify_email_request",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=POST_EMAIL_VERIFY_RESPONSES,
)
async def verify_email_request(
    data: UserEmailVerifyRequestSchema,
    user: CurrentUserDependency,
    verification: EmailVerificationDependency,
):
    """Запросить подтверждение почты"""

    await verification.verify_email_request(user, data.frontend_url)


@router.get(
    "/verify",
    summary="Подтвердить email",
    operation_id="auth:verify_email",
    response_model=UserReadSchema,
    responses=GET_EMAIL_VERIFY_RESPONSES,
)
async def verify_email(token: str, verification: EmailVerificationDependency):
    """Подтвердить адрес из токена"""

    return await verification.verify_email(token)
