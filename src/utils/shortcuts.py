from pathlib import Path
from typing import Any
from uuid import uuid4

from src.core.config import settings
from src.models.types.file_resource import InvalidFile
from src.schemas.error import ErrorCodeReasonSchema
from src.utils.enums import FileCategory


def get_http_error_detail(
    code: str,
    reason: str,
    error_fields: list[str] | None = None,
    errors: dict[str | int, Any] | None = None,
) -> dict[str, Any]:
    """Получить словарь для описания HTTPException"""

    error = ErrorCodeReasonSchema(
        code=code, reason=reason, error_fields=error_fields, errors=errors
    )
    return error.model_dump()


def get_unique_filename(filename: str) -> str:
    """Получить уникальное имя с uuid4 вначале"""

    new_filename = f"{uuid4()}_{filename}"
    return new_filename


def create_path_to_file(
    category: FileCategory,
    id_: int | str,
    filename: str | None,
    optional_part: int | str | None = None,
) -> Path:
    """
    Построить путь до файла

    :param category: Категория файла
    :param id_: Id записи
    :param filename: Название исходного файла
    :param instance_id: Опциональный, нужен для вложенной структуры файлов
    :raises InvalidFile: Невалидный файл
    :return: Полный путь к файлу
    """

    if not filename:
        raise InvalidFile

    extension = filename.rsplit(".")[-1]
    media_path = settings.ABSOLUTE_MEDIA_ROOT

    match category:
        case FileCategory.test:
            path = media_path / FileCategory.test / f"{id_}.{extension}"

        case _:
            raise OSError

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def is_float(number_string: str | Any | None) -> bool:
    """Проверяет является ли строка float числом"""

    if number_string is None:
        return False

    try:
        float(number_string)
    except ValueError:
        return False
    return True
