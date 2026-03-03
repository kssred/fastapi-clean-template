from typing import Any, Optional, Union

from src.schemas.base import BaseSchema


class ErrorSchema(BaseSchema):
    detail: "ErrorCodeReasonSchema"


class ErrorCodeReasonSchema(BaseSchema):
    code: str
    reason: str
    error_fields: Optional[list[str]]
    errors: Optional[dict[Union[str, int], Any]]
