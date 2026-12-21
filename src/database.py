from typing import TypeVar

from sqlalchemy import MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.core.config import settings

engine_params = {
    "pool_size": 10,
    "pool_timeout": 30,
    "pool_recycle": 3600,
    "pool_pre_ping": True,
    "max_overflow": 5,
}

async_engine = create_async_engine(
    settings.DB.URL,
    **engine_params,
    echo=False,
)
async_session_maker = async_sessionmaker(
    async_engine, class_=AsyncSession, expire_on_commit=False
)


class BaseModel(DeclarativeBase):
    type_annotation_map = {
        dict: JSONB,
        list[dict]: JSONB,
        list: JSONB,
    }
    repr_cols_num = 3
    repr_cols = ()
    metadata = MetaData()

    def __repr__(self):
        """Relationships не используются в repr(), т.к. могут вести к неожиданным подгрузкам"""

        cols = []
        for idx, col in enumerate(self.__table__.columns.keys()):
            if col in self.repr_cols or idx < self.repr_cols_num:
                cols.append(f"{col}={getattr(self, col)}")

        return f"<{self.__class__.__name__} {', '.join(cols)}>"


BASE_MODEL_co = TypeVar("BASE_MODEL_co", covariant=True, bound=BaseModel)
