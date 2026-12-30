from contextlib import asynccontextmanager
from logging import getLogger
from logging.config import dictConfig

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.exceptions import RedisError

from src.api.handlers import register_exception_handlers
from src.api.router import router
from src.core.config import settings
from src.core.taskiq import broker
from src.events import check_db_connection
from src.logs.config import LOG_CONFIG
from src.middlewares import CacheMiddleware, RequestLoggingMiddleware
from src.offline import set_offline
from src.service.cache import cache
from src.utils.response import ORJSONResponse

logger = getLogger(__name__)

DOCS_URL = "/docs" if settings.ENV_STATE != "PRODUCTION" else None

if settings.ENV_STATE != "TEST":
    dictConfig(LOG_CONFIG)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await check_db_connection()

    try:
        await broker.startup()
    except RedisError:
        logger.warning("Очередь Taskiq недоступна при запуске API")

    try:
        yield
    finally:
        try:
            await broker.shutdown()
        finally:
            await cache.close()


# FastAPI app
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.PROJECT_VERSION,
    swagger_ui_parameters=settings.SWAGGER.model_dump(),
    docs_url=None,
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    strict_content_type=False,
)
set_offline(app, DOCS_URL)

# API Routers
register_exception_handlers(app)
app.include_router(router)

# Middlewares
app.add_middleware(CacheMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS.ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if __name__ == "__main__":
    uvicorn.run(app, host="localhost", port=8000, reload=True)
