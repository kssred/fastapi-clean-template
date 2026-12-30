from pydantic import HttpUrl, ValidationError

from src.service.auth.exceptions import InvalidFrontendURL


def allowed_frontend_url(url: str | HttpUrl, urls: list[HttpUrl]) -> str:
    """Разрешить только полное совпадение с настроенной страницей фронтенда"""

    try:
        page = HttpUrl(url)
    except ValidationError as exc:
        raise InvalidFrontendURL from exc

    if page not in urls:
        raise InvalidFrontendURL

    return str(page)
