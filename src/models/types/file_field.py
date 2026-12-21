from pathlib import Path, PosixPath
from typing import Any

from sqlalchemy import Dialect
from sqlalchemy.sql.type_api import UserDefinedType

from src.core.config import settings
from src.models.types.file_resource import FileResource


class FileField(UserDefinedType):
    cache_ok = True

    def __init__(self, upload_to: str):
        self.upload_to = settings.MEDIA_URL / upload_to

    def get_col_spec(self, **kw: Any) -> str:
        return "VARCHAR(1000)"

    def bind_processor(self, dialect: Dialect):
        def process(value: Path | None) -> str | None:
            if value:
                assert value.is_absolute()

                path_parts = value.parts
                start_index = next(
                    (i for i, part in enumerate(path_parts) if part == "media"), None
                )
                if not start_index:
                    raise ValueError(
                        "Неверный путь к файлу. Все файлы должны быть внутри папки media"
                    )

                # Составляем новый путь, начиная с папки после 'media'
                new_path = Path(*path_parts[start_index + 1 :])
                return new_path.as_posix()

            return None

        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None

            posix_path = PosixPath(value)
            path = settings.ABSOLUTE_MEDIA_ROOT / posix_path
            return FileResource(posix_path, path, self)

        return process
