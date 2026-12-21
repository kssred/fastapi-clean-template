from datetime import datetime
from uuid import UUID

from pydantic import EmailStr, Field, HttpUrl

from src.schemas.base import BaseSchema


class UserReadSchema(BaseSchema):
    id: UUID
    email: EmailStr
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class UserCreateSchema(BaseSchema):
    email: EmailStr
    password: str


class UserUpdateSchema(BaseSchema):
    email: EmailStr | None = Field(default=None)


class UserPasswordChangeSchema(BaseSchema):
    old_password: str
    new_password: str


class UserEmailChangeSchema(BaseSchema):
    email: EmailStr
    frontend_url: HttpUrl


class UserLoginSchema(BaseSchema):
    email: str
    password: str


class PasswordValidateSchema(BaseSchema):
    password: str


class TokenRefreshSchema(BaseSchema):
    refresh_token: str


class UserEmailVerifyRequestSchema(BaseSchema):
    frontend_url: HttpUrl


class UserEmailVerifySchema(BaseSchema):
    confirm_token: str


class UserPasswordResetRequestSchema(BaseSchema):
    email: EmailStr
    frontend_url: HttpUrl


class UserPasswordResetSchema(BaseSchema):
    password: str
