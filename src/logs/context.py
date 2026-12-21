import logging
from contextvars import ContextVar
from copy import copy

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> logging.LogRecord:
        result = copy(record)
        result.__dict__["request_id"] = request_id_var.get()
        return result
