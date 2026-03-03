from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Union


def get_month_start_end(date_: date) -> tuple[date, date]:
    """Получить первый и последний день месяца"""

    start_of_month = date_.replace(day=1)
    if date_.month == 12:
        next_month = date_.replace(year=date_.year + 1, month=1, day=1)
    else:
        next_month = date_.replace(month=date_.month + 1, day=1)

    end_of_month = next_month - timedelta(days=1)

    return start_of_month, end_of_month


def is_last_month_day(day: Union[date, datetime]) -> bool:
    """Проверяет последний ли день месяца"""

    last_month_day = monthrange(day.year, day.month)[1]

    if last_month_day != day.day:
        return False

    return True
