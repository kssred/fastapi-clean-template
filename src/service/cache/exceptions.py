from src.exceptions import ProjectException


class CacheError(ProjectException):
    reason = "Ошибка сервиса кеширования"


class CacheBackendError(CacheError):
    reason = "Ошибка взаимодействия с хранилищем кеша"
