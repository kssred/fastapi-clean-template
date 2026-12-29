from fastapi import APIRouter, HTTPException, status

from src.api.dependencies import CurrentUserDependency, UserVerificatorDependency
from src.api.error import AuthErrorCode, MailErrorCode
from src.api.openapi.auth.email import (
    GET_EMAIL_VERIFY_RESPONSES,
    POST_EMAIL_VERIFY_RESPONSES,
)
from src.schemas.user import UserEmailVerifyRequestSchema, UserReadSchema
from src.service.auth.exceptions import InvalidTokenError as AuthInvalidToken
from src.service.auth.exceptions import UserAlreadyVerified
from src.service.tasks import TaskEnqueueError
from src.utils.shortcuts import get_http_error_detail

router = APIRouter()


@router.post(
    "/verify",
    summary="Оправить ссылку для подтверждения email",
    operation_id="auth:verify_email_request",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=POST_EMAIL_VERIFY_RESPONSES,
)
async def verify_email_request(
    data: UserEmailVerifyRequestSchema,
    user: CurrentUserDependency,
    user_verificator: UserVerificatorDependency,
):
    try:
        return await user_verificator.verify_email_request(user, data.frontend_url)
    except UserAlreadyVerified as e:
        status_code = status.HTTP_409_CONFLICT
        error_code = AuthErrorCode.USER_ALREADY_VERIFIED
        reason = e.reason
    except TaskEnqueueError:
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        error_code = MailErrorCode.SEND_ERROR
        reason = "Не удалось создать запрос на подтверждение почты"

    raise HTTPException(
        status_code=status_code,
        detail=get_http_error_detail(code=error_code, reason=reason),
    )


@router.get(
    "/verify",
    summary="Подтвердить email",
    operation_id="auth:verify_email",
    response_model=UserReadSchema,
    responses=GET_EMAIL_VERIFY_RESPONSES,
)
async def verify_email(token: str, user_verificator: UserVerificatorDependency):
    try:
        return await user_verificator.verify_email(token)
    except AuthInvalidToken as e:
        error_code = AuthErrorCode.BAD_TOKEN
        status_code = status.HTTP_409_CONFLICT
        reason = e.reason

    raise HTTPException(
        status_code=status_code,
        detail=get_http_error_detail(code=error_code, reason=reason),
    )
