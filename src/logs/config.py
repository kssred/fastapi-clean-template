from src.core.config import settings

LOG_LEVEL = settings.LOG.LEVEL if settings.ENV_STATE == "PRODUCTION" else "DEBUG"
TASKIQ_LOG_LEVEL = "INFO"

if settings.ENV_STATE == "PRODUCTION":
    handler = {
        "level": LOG_LEVEL,
        "class": "logging.StreamHandler",
        "stream": "ext://sys.stdout",
        "formatter": "json",
        "filters": ["request_id"],
    }
else:
    handler = {
        "level": "DEBUG",
        "class": "logging.StreamHandler",
        "stream": "ext://sys.stdout",
        "formatter": "default",
        "filters": ["request_id"],
    }

LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {
            "()": "src.logs.context.RequestContextFilter",
        },
    },
    "formatters": {
        "default": {
            "()": "src.logs.formatter.ColorFormatter",
        },
        "json": {
            "()": "src.logs.formatter.JSONLogFormatter",
            "app_name": settings.PROJECT_NAME,
            "app_env": settings.ENV_STATE,
        },
    },
    "handlers": {
        "console": handler,
        "null": {
            "class": "logging.NullHandler",
        },
    },
    "root": {
        "level": LOG_LEVEL,
        "handlers": ["console"],
    },
    "loggers": {
        name: {
            "handlers": [],
            "level": "NOTSET",
            "propagate": True,
        }
        for name in (
            "__main__",
            "src",
            "taskiq",
            "uvicorn",
            "uvicorn.error",
            "gunicorn",
            "gunicorn.error",
            "gunicorn.http",
            "gunicorn.http.wsgi",
        )
    },
}


LOG_CONFIG["loggers"]["taskiq"]["level"] = TASKIQ_LOG_LEVEL


for logger in [
    "uvicorn",
    "uvicorn.access",
    "uvicorn.error",
    "gunicorn",
    "gunicorn.access",
    "gunicorn.error",
    "gunicorn.http",
    "gunicorn.http.wsgi",
]:
    LOG_CONFIG["loggers"][logger] = {
        "handlers": [],
        "propagate": False,
    }
