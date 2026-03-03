import locale
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional, Union
from uuid import uuid4

from fastapi import Request

from src.core.config import settings
from src.models.types.file_resource import InvalidFile
from src.schemas.error import ErrorCodeReasonSchema
from src.utils.enums import FileCategory


def get_http_error_detail(
    code: str,
    reason: str,
    error_fields: Optional[list[str]] = None,
    errors: Optional[dict[Union[str, int], Any]] = None,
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
    id_: Union[int, str],
    filename: Optional[str],
    optional_part: Optional[Union[int, str]] = None,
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
        case FileCategory.report:
            directory = media_path / FileCategory.report / f"{id_}"
            directory.mkdir(parents=True, exist_ok=True)

            path = directory / filename

        case FileCategory.chat:
            path = media_path / FileCategory.chat / f"{id_}.{extension}"

        case FileCategory.feed:
            path = media_path / FileCategory.feed / f"{id_}_{optional_part}.{extension}"
        case FileCategory.source_feed:
            path = media_path / FileCategory.feed / f"source/{id_}_source.{extension}"

        case FileCategory.feedback:
            path = media_path / FileCategory.feedback / f"{str(id_)}.{extension}"

        case FileCategory.supplier:
            path = media_path / "suppliers" / f"{str(id_)}" / f"logo.{extension}"

        case FileCategory.agent_request:
            path = (
                media_path
                / "suppliers"
                / str(id_)
                / "requests"
                / f"{uuid4()}.{extension}"
            )

        case _:
            raise OSError

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def is_float(number_string: Optional[str | Any]) -> bool:
    """Проверяет является ли строка float числом"""

    if number_string is None:
        return False

    try:
        float(number_string)
    except ValueError:
        return False
    return True


def get_absolute_url_to_django_admin(
    app_label: str, model_name: str, instance_id: Union[str, int]
) -> str:
    django_base_url = (
        f"{settings.DJANGO_ADMIN.PROTOCOL}://{settings.DJANGO_ADMIN.DOMAIN}/admin"
    )
    return f"{django_base_url}/{app_label}/{model_name.lower()}/{instance_id}/"


def get_absolute_url(request: Request, path: str) -> str:
    return f"{settings.DJANGO_ADMIN.PROTOCOL}://{settings.DJANGO_ADMIN.DOMAIN}/{path.lstrip('/')}"


@contextmanager
def tmp_locale(name: str):
    saved = locale.setlocale(locale.LC_TIME)

    try:
        locale.setlocale(locale.LC_TIME, name)
        yield
    finally:
        locale.setlocale(locale.LC_TIME, saved)
