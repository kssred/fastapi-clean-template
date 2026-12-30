from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.api.error import AuthErrorCode, MailErrorCode, UserErrorCode
from src.exceptions import ProjectException
from src.service.auth.exceptions import (
    InvalidCredentials,
    InvalidFrontendURL,
    InvalidPassword,
    InvalidRegistrationPassword,
    InvalidTokenError,
    PasswordMatch,
    PasswordMismatch,
    UserAlreadyExist,
    UserAlreadyVerified,
    UserNotExist,
)
from src.service.tasks import TaskEnqueueError
from src.utils.repository.exceptions import ConnectionError, RepositoryException
from src.utils.shortcuts import get_http_error_detail

ERRORS: dict[type[ProjectException], tuple[int, str]] = {
    InvalidCredentials: (400, AuthErrorCode.BAD_CREDENTIALS),
    InvalidFrontendURL: (422, AuthErrorCode.INVALID_FRONTEND_URL),
    InvalidRegistrationPassword: (400, AuthErrorCode.INVALID_PASSWORD),
    InvalidPassword: (409, AuthErrorCode.INVALID_PASSWORD),
    InvalidTokenError: (409, AuthErrorCode.BAD_TOKEN),
    PasswordMatch: (409, AuthErrorCode.USER_PASSWORD_MATCH),
    PasswordMismatch: (409, AuthErrorCode.USER_PASSWORD_MISMATCH),
    UserAlreadyExist: (409, UserErrorCode.USER_ALREADY_EXIST),
    UserAlreadyVerified: (409, AuthErrorCode.USER_ALREADY_VERIFIED),
    UserNotExist: (404, UserErrorCode.USER_NOT_EXIST),
    TaskEnqueueError: (503, MailErrorCode.SEND_ERROR),
    RepositoryException: (500, "REPOSITORY_ERROR"),
    ConnectionError: (503, "DATABASE_UNAVAILABLE"),
}


async def handle_error(request: Request, exc: Exception) -> JSONResponse:
    """Преобразовать ожидаемое исключение в единый формат ошибок API"""

    if not isinstance(exc, ProjectException):
        raise exc

    status, code = next(ERRORS[cls] for cls in type(exc).__mro__ if cls in ERRORS)
    reason = exc.reason
    fields = getattr(exc, "error_fields", None)

    if isinstance(exc, RepositoryException):
        reason = "Ошибка доступа к данным"
        fields = None

    if isinstance(exc, InvalidRegistrationPassword):
        fields = ["password"]

    if isinstance(exc, InvalidFrontendURL):
        fields = ["frontend_url"]

    if isinstance(exc, TaskEnqueueError):
        reason = {
            "reset_password_request": "Не удалось создать запрос на восстановление пароля",
            "verify_email_request": "Не удалось создать запрос на подтверждение почты",
        }.get(request.scope["route"].name, reason)

    return JSONResponse(
        status_code=status,
        content={"detail": get_http_error_detail(code, reason, fields)},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Зарегистрировать обработчики известных ошибок приложения"""

    for error in ERRORS:
        app.add_exception_handler(error, handle_error)
