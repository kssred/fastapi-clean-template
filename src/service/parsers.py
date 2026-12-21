from collections.abc import Iterable, Mapping
from urllib.parse import parse_qs, parse_qsl, quote, unquote, urlencode, urlparse


class URLParser:
    @classmethod
    def quote_url(cls, text: str) -> str:
        return quote(text, safe="")

    @classmethod
    def unquote_url(cls, text: str) -> str:
        return unquote(text)

    @classmethod
    def get_query_params(
        cls, url: str, params: Iterable[str]
    ) -> dict[str, list[str] | None]:
        parsed_url = urlparse(url)
        query_params = parse_qs(parsed_url.query)

        query_params_values = {}
        for param in params:
            query_params_values[param] = query_params.get(param)

        return query_params_values

    @classmethod
    def add_query_params(
        cls, url: str, params: Mapping[str, str | int | float | bool]
    ) -> str:
        """Добавляет или обновляет query-параметры URL"""

        parsed_url = urlparse(url)
        query_params = dict(parse_qsl(parsed_url.query, keep_blank_values=True))
        query_params.update({key: str(value) for key, value in params.items()})

        return parsed_url._replace(query=urlencode(query_params)).geturl()
