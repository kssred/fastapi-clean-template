from typing import Annotated

from fastapi import Depends

from src.api.providers import (
    get_auth_service,
    get_email_verification_service,
    get_password_service,
    get_user_service,
)
from src.api.security.config import authenticator
from src.core.types.user import UserProtocol
from src.service.auth.login import AuthService
from src.service.auth.passwords import PasswordService
from src.service.auth.service import UserService
from src.service.auth.verificator import EmailVerificationService
from src.service.mail import EmailService, get_email_service

get_optional_user = authenticator.current_user(optional=True)
get_current_user = authenticator.current_user(active=True)
get_refresh_user = authenticator.current_user(active=True, refresh=True)

# service
UserServiceDependency = Annotated[UserService, Depends(get_user_service)]
EmailVerificationDependency = Annotated[
    EmailVerificationService, Depends(get_email_verification_service)
]
PasswordServiceDependency = Annotated[PasswordService, Depends(get_password_service)]
AuthServiceDependency = Annotated[AuthService, Depends(get_auth_service)]
EmailServiceDependency = Annotated[EmailService, Depends(get_email_service)]

# Auth
OptionalUserDependency = Annotated[UserProtocol, Depends(get_optional_user)]
CurrentUserDependency = Annotated[UserProtocol, Depends(get_current_user)]
RefreshUserDependency = Annotated[UserProtocol, Depends(get_refresh_user)]

# Other
