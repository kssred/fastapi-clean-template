import json
import logging
import math
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

_SECRET_PARTS = (
    "password",
    "passwd",
    "token",
    "secret",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "credential",
    "private_key",
)

_EXCLUDED_FIELDS = {
    "body",
    "request_body",
    "response_body",
    "headers",
    "request_headers",
    "response_headers",
    "file",
    "files",
    "screenshot_base64",
}

_STANDARD_FIELDS = frozenset(logging.makeLogRecord({}).__dict__) | {
    "message",
    "asctime",
    "request_id",
    "data",
}


def sanitize(value: object, depth: int = 0) -> object:
    if depth > 10:
        return "<max-depth>"

    if isinstance(value, Mapping):
        result: dict[str, object] = {}

        for key, item in value.items():
            if not isinstance(key, str):
                continue

            normalized = key.lower().replace("-", "_")
            if normalized in _EXCLUDED_FIELDS:
                continue

            if any(part in normalized for part in _SECRET_PARTS):
                result[key] = "***"
            else:
                result[key] = sanitize(item, depth + 1)

        return result

    if isinstance(value, (list, tuple)):
        return [sanitize(item, depth + 1) for item in value]

    if isinstance(value, Enum):
        return sanitize(value.value, depth + 1)

    if value is None or isinstance(value, (str, bool, int)):
        return value

    if isinstance(value, float):
        return value if math.isfinite(value) else None

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, (UUID, Decimal)):
        return str(value)

    # Не вызываем repr()/str() произвольного объекта:
    # они могут раскрывать секреты.
    return f"<{type(value).__name__}>"


def extract_data(record: logging.LogRecord) -> dict[str, object]:
    fields = vars(record)

    data = {key: value for key, value in fields.items() if key not in _STANDARD_FIELDS}

    explicit_data = fields.get("data")

    if isinstance(explicit_data, Mapping):
        data.update(explicit_data)
    elif explicit_data is not None:
        data["value"] = explicit_data

    return data


class JSONLogFormatter(logging.Formatter):
    def __init__(
        self,
        *,
        app_name: str,
        app_env: str,
    ) -> None:
        super().__init__()

        self._app_name = app_name
        self._app_env = app_env

    def format(self, record: logging.LogRecord) -> str:
        fields = vars(record)

        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "app_name": self._app_name,
            "app_env": self._app_env,
            "process_id": record.process,
            "thread_id": record.thread,
            "request_id": fields.get("request_id"),
            "source": {
                "file": record.pathname,
                "function": record.funcName,
                "line": record.lineno,
            },
            "data": sanitize(extract_data(record)),
        }

        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        elif record.exc_text:
            entry["exception"] = record.exc_text

        if record.stack_info:
            entry["stack"] = record.stack_info

        return json.dumps(
            entry,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )


class ColorFormatter(logging.Formatter):
    RESET = "\033[0m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    HIGH_BLUE = "\033[94m"
    LEVEL_COLORS = {
        logging.DEBUG: "\033[34m",  # blue
        logging.INFO: "\033[32m",  # green
        logging.WARNING: "\033[33m",  # yellow
        logging.ERROR: "\033[31m",  # red
        logging.CRITICAL: "\033[1;31m",  # bold red
    }

    def format(self, record: logging.LogRecord) -> str:
        level_color = self.LEVEL_COLORS.get(record.levelno, "")
        time = self.formatTime(record, self.datefmt)
        message = record.getMessage()

        if hasattr(record, "request_id") and record.request_id:  # type: ignore
            request_id = f"{self.HIGH_BLUE}request_id={record.request_id}{self.RESET} - "  # type: ignore
        else:
            request_id = ""

        process = ""
        if record.name.partition(".")[0] == "taskiq":
            process = f"{self.DIM}[{record.processName}]{self.RESET} | "

        output = (
            f"{self.DIM}{time}{self.RESET} | "
            f"{level_color}{record.levelname:<8}{self.RESET} | "
            f"{process}"
            f"{self.CYAN}"
            f"{record.name}:{record.funcName}:{record.lineno}"
            f"{self.RESET} - "
            f"{request_id}"
            f"{message}"
        )
        data = sanitize(extract_data(record))

        if data:
            serialized_data = json.dumps(
                data,
                ensure_ascii=False,
                allow_nan=False,
                separators=(", ", ": "),
            )
            output += f" {self.DIM}| {serialized_data}{self.RESET}"

        # logging.exception(...) / exc_info=True
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
            output += f"\n{level_color}{record.exc_text}{self.RESET}"

        # stack_info=True
        if record.stack_info:
            output += f"\n{self.DIM}{record.stack_info}{self.RESET}"

        return output
