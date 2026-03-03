import asyncio
from logging import getLogger
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from src.core.config import settings
from src.exceptions import ProjectException

if TYPE_CHECKING:
    from src.models.types.file_field import FileField

logger = getLogger(__name__)


class InvalidFile(ProjectException):
    reason = "Невалидный формат файла"


class FileResource:
    """Класс для работы с файлами"""

    def __init__(self, posix_path: Path, file: Path, field: "FileField"):
        self._posix_path = posix_path
        self._file = file
        self._field = field

    def __str__(self) -> str:
        if self.media_url:
            return self.media_url

        return ""

    async def delete(self):
        """
        Удалить файл из ОС

        :raises OSError: Ошибка при удалении
        :return: None
        """

        try:
            await asyncio.to_thread(self._file.unlink)
        except OSError as e:
            logger.warning("Ошибка при удалении файла", exc_info=e)
            raise e

    @property
    def file(self) -> Path:
        return self._file

    @property
    def filename(self) -> str:
        return self._file.name

    @property
    def media_url(self) -> Optional[str]:
        if len(str(self._posix_path)) > 1:
            return (settings.MEDIA_URL / self._posix_path).as_posix()

        return None
