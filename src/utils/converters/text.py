from typing import Optional

from .constants import EN_CHARS, RU_CHARS, EN_RU_SYMBOLS


def fix_keyboard_layout(search: str) -> Optional[str]:
    """
    Преобразует текст, набранный в английской раскладке, в русскую раскладку (qwerty -> йцукен)
    """

    has_en = any(c in EN_CHARS for c in search)
    has_ru = any(c in RU_CHARS for c in search)

    if not (has_en and not has_ru):
        return

    result = []
    for char in search:
        if char == " " or char.isdigit():
            result.append(char)
        else:
            result.append(EN_RU_SYMBOLS.get(char, char))

    return "".join(result)
