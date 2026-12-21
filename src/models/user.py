from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression

from src.database import BaseModel
from src.models.types import created_at, updated_at, uuid_pk


class UserModel(BaseModel):
    __tablename__ = "user"

    id: Mapped[uuid_pk]
    email: Mapped[str] = mapped_column(String(length=320), comment="Email адрес")
    hashed_password: Mapped[str] = mapped_column(
        String(1024), comment="Захешированный пароль"
    )
    is_active: Mapped[bool] = mapped_column(
        server_default=expression.true(), comment="Активен?"
    )
    is_verified: Mapped[bool] = mapped_column(
        server_default=expression.false(), comment="Подтверждён?"
    )
    created_at: Mapped[created_at]
    updated_at: Mapped[updated_at]

    __table_args__ = (
        Index("user_email_key", func.lower(email), unique=True),
        {"comment": "Пользователи"},
    )

    repr_cols = ("id", "email", "is_active")


class UserSessionModel(BaseModel):
    __tablename__ = "user_session"

    id: Mapped[uuid_pk]
    hash: Mapped[bytes] = mapped_column(
        LargeBinary(32), unique=True, comment="Хеш сессии"
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), comment="ID пользователя"
    )
    user_agent: Mapped[str | None] = mapped_column(
        nullable=True, comment="Браузер/устройство"
    )
    created_at: Mapped[created_at]
    updated_at: Mapped[updated_at]
    expired_at: Mapped[datetime] = mapped_column(comment="Когда истекает")
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=text("TIMEZONE('utc', now())"),
        comment="Последняя активность",
    )

    __table_args__ = (
        UniqueConstraint("user_id", "user_agent", name="user_session_user_agent_key"),
        CheckConstraint("octet_length(hash) = 32", name="user_session_hash_check"),
        CheckConstraint(
            "expired_at > created_at", name="user_session_created_at_check"
        ),
        Index("user_session_user_id_idx", "user_id"),
        Index("user_session_expired_at_idx", "expired_at"),
        {"comment": "Сессии пользователей"},
    )


class PasswordResetRequestModel(BaseModel):
    __tablename__ = "password_reset_request"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    expires_at: Mapped[datetime]

    __table_args__ = ({"comment": "Запросы на смену пароля"},)
