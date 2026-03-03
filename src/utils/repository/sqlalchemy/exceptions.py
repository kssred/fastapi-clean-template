from src.exceptions import ProjectException


class BadFilterFormat(ProjectException):
    reason = "Неверный формат фильтра"


class EmptyFilterValue(BadFilterFormat):
    reason = "Пустое значение value"


class BadLoadFormat(ProjectException):
    reason = "Неверный формат для загрузки полей"


class BadSortFormat(ProjectException):
    reason = "Неверный формат для сортировки"
