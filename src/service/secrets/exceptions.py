from src.exceptions import ProjectException


class SecretServiceError(ProjectException):
    reason = "Ошибка сервиса работы с секретами"


class InvalidToken(SecretServiceError):
    reason = "Невалидный токен"


class InvalidEncryptedData(ProjectException, ValueError):
    reason = "Повреждённые данные, неверный ключ или контекст"
