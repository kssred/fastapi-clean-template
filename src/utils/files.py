from copy import deepcopy
from io import BytesIO, IOBase
from os import PathLike
from typing import AsyncGenerator, Union

import aiofiles
import magic

from src.utils.asyncio import run_in_threadpool


async def read_chunks_from_file(
    file_path: PathLike, chunk_size: int
) -> AsyncGenerator[bytes, None]:
    """
    Асинхронно и "пачками" читать данные из файла

    :param file_path: Путь к файлу
    :param chunk_size: Размер одной "пачки"
    """

    async with aiofiles.open(file_path, "rb") as file:
        while chunk := await file.read(chunk_size):
            yield chunk


async def read_chunks_from_io(
    io: IOBase, chunk_size: int
) -> AsyncGenerator[bytes, None]:
    """
    Асинхронно и "пачками" читать данные из IO-объекта

    :param io: IO-объект
    :param chunk_size: Размер одной "пачки"
    """

    while chunk := await run_in_threadpool(io.read, chunk_size):
        yield chunk


def detect_mime_type(data: Union[BytesIO, bytes]) -> str:
    if not isinstance(data, bytes):
        bytes_ = deepcopy(data).getvalue()
    else:
        bytes_ = data

    try:
        mimetype = magic.from_buffer(bytes_, mime=True)
        return mimetype
    except Exception as e:
        raise ValueError(f"Ошибка при определении MIME type: {e}")
