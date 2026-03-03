from contextlib import asynccontextmanager
from logging.config import dictConfig

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.v1.api import api_router
from src.core.config import settings
from src.events import check_db_connection, init_cache_service
from src.logs.config import LOG_CONFIG
from src.middlewares import LoggingMiddleware
from src.offline import set_offline
from src.utils.response import ORJSONResponse

DOCS_URL = "/docs" if settings.ENV_STATE != "PRODUCTION" else None
ROOT_PATH = "/main" if settings.ENV_STATE in ["PRODUCTION", "STAGING"] else "/api"

if settings.ENV_STATE != "TEST":
    dictConfig(LOG_CONFIG)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await check_db_connection()
    await init_cache_service()

    yield


# FastAPI app
app = FastAPI(
    root_path=ROOT_PATH,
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
app.include_router(api_router)

# Middlewares
app.add_middleware(LoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS.ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if __name__ == "__main__":
    uvicorn.run(app, host="localhost", port=8000, reload=True)
