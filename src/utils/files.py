from collections.abc import AsyncGenerator
from copy import deepcopy
from io import BytesIO, IOBase
from os import PathLike

import aiofiles
import magic

from src.utils.asyncio import run_in_threadpool


async def read_chunks_from_file(
    file_path: PathLike, chunk_size: int
) -> AsyncGenerator[bytes]:
    """
    Асинхронно и "пачками" читать данные из файла

    :param file_path: Путь к файлу
    :param chunk_size: Размер одной "пачки"
    """

    async with aiofiles.open(file_path, "rb") as file:
        while chunk := await file.read(chunk_size):
            yield chunk


async def read_chunks_from_io(io: IOBase, chunk_size: int) -> AsyncGenerator[bytes]:
    """
    Асинхронно и "пачками" читать данные из IO-объекта

    :param io: IO-объект
    :param chunk_size: Размер одной "пачки"
    """

    while chunk := await run_in_threadpool(io.read, chunk_size):
        yield chunk


def detect_mime_type(data: BytesIO | bytes) -> str:
    bytes_ = deepcopy(data).getvalue() if not isinstance(data, bytes) else data

    try:
        mimetype = magic.from_buffer(bytes_, mime=True)
        return mimetype
    except Exception as e:
        raise ValueError("Ошибка при определении MIME type") from e
