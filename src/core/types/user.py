from datetime import datetime
from typing import Protocol
from uuid import UUID


class UserProtocol(Protocol):
    id: UUID
    email: str
    hashed_password: str
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class UserSessionProtocol(Protocol):
    id: UUID
    hash: bytes
    user_id: UUID
    user_agent: str | None
    created_at: datetime
    expired_at: datetime
    last_activity_at: datetime


class PasswordResetRequestProtocol(Protocol):
    user_id: UUID
    token_hash: bytes
    expires_at: datetime
