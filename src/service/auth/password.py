import secrets
import string
from abc import ABC, abstractmethod
from random import SystemRandom

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

from src.service.auth.exceptions import InvalidPassword

_sysrand = SystemRandom()
sys_choice = _sysrand.choice

RANDOM_STRING_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


class PasswordHelperABC(ABC):
    @abstractmethod
    def verify_and_update(
        self, plain_password: str, hashed_password: str
    ) -> tuple[bool, str | None]:
        """
        Проверяет совпадает ли исходный пароль с захешированным и обновляет хеш пароля, если это необходимо

        :param plain_password: Исходный пароль
        :param hashed_password: Хеш пароля
        :return: 3 возможных случая
        * (False, None) - пароли не совпали
        * (True, None) - пароли совпали, хеш не требуется обновлять
        * (True, str) - пароли совпали, но текущий хеш необходимо обновить
        """
        raise NotImplementedError()  # pragma: no cover

    @abstractmethod
    def hash(self, password: str, salt: str | None = None) -> str:
        """
        Хеширует исходный пароль

        :param password: Пароль, хеш которого надо получить
        :param salt: Соль, добавляемая к хешу пароля
        :return: захешированный пароль
        """
        raise NotImplementedError()  # pragma: no cover

    @abstractmethod
    def generate(self, length: int = 10) -> str:
        """
        Генерирует исходный пароль (не захешированный)

        :return: Сгенерированный пароль
        """
        raise NotImplementedError()  # pragma: no cover


class Argon2PasswordHelper(PasswordHelperABC):
    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=3,
            memory_cost=65536,
            parallelism=4,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )

    def hash(self, password: str, salt: str | None = None) -> str:
        if not password:
            raise InvalidPassword("Пароль не может быть пустым")

        return self._hasher.hash(password)

    def verify_and_update(
        self,
        plain_password: str,
        hashed_password: str,
    ) -> tuple[bool, str | None]:
        try:
            self._hasher.verify(hashed_password, plain_password)
        except VerificationError, InvalidHashError:
            return False, None

        if self._hasher.check_needs_rehash(hashed_password):
            return True, self.hash(plain_password)

        return True, None

    def generate(self, length: int = 16) -> str:
        if length < 1:
            raise ValueError("Длина пароля должна быть положительной")

        alphabet = string.ascii_letters + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(length))
