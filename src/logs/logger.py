import logging
from collections.abc import MutableMapping
from typing import Any, Self


class AppLogger(logging.LoggerAdapter[logging.Logger]):
    def process(
        self,
        msg: object,
        kwargs: MutableMapping[str, Any],
    ) -> tuple[object, MutableMapping[str, Any]]:
        extra = dict(kwargs.pop("extra", None) or {})

        data = {**(self.extra or {}), **extra.pop("data", {}), **extra}

        for key in list(kwargs):
            if key not in {"exc_info", "stack_info", "stacklevel"}:
                data[key] = kwargs.pop(key)

        kwargs["extra"] = {"data": data}

        return msg, kwargs

    def bind(self, **fields: object) -> Self:
        return type(self)(
            self.logger,
            {
                **(self.extra or {}),
                **fields,
            },
        )


def get_logger(name: str) -> AppLogger:
    return AppLogger(logging.getLogger(name), {})
