from typing import Any

from src.schemas.base import BaseSchema


class ErrorSchema(BaseSchema):
    detail: ErrorCodeReasonSchema


class ErrorCodeReasonSchema(BaseSchema):
    code: str
    reason: str
    error_fields: list[str] | None
    errors: dict[str | int, Any] | None
