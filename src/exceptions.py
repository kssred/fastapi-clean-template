class ProjectException(Exception):
    reason: str = "Ошибка проекта"

    def __init__(self, reason: str | None = None) -> None:
        """
        Создать исключение с сообщением класса или указанной причиной

        :param reason: Текст ошибки для конкретного случая
        """

        self.reason = self.reason if reason is None else reason
        super().__init__(self.reason)


class ErrorFieldsMixin:
    error_fields: list[str] | None

    def __init__(self, *args, error_fields: list[str], **kwargs) -> None:
        """
        Сохранить поля, к которым относится ошибка

        :param error_fields: Имена полей с ошибками
        """

        super().__init__(*args, **kwargs)
        self.error_fields = error_fields


class NotExistException(ProjectException):
    reason = "Объект не найден"
    error_fields: list[str] | None = None
