from pydantic import BaseModel


class RequestJSONLogSchema(BaseModel):
    """Схема части запросов-ответов лога в формате JSON"""

    url: str
    referer: str
    protocol: str
    method: str
    path: str
    host: str
    size: int
    content_type: str
    headers: dict[str, str]
    body: str
    direction: str
    remote_ip: str
    response_status_code: int
    response_size: int
    response_headers: dict[str, str]
    response_body: str
    duration: int
