from collections.abc import Sequence

from anyio import CapacityLimiter, to_thread

from src.service.auth.exceptions import InvalidPassword
from src.service.auth.password import PasswordHelperABC
from src.service.validators.base import ValidatorABC
from src.service.validators.exceptions import PasswordValidationError


class PasswordPolicy:
    def __init__(
        self,
        helper: PasswordHelperABC,
        validators: Sequence[ValidatorABC],
        concurrency: int,
    ) -> None:
        """Подготовить правила проверки паролей и ограничить параллелизм Argon2"""

        self.helper = helper
        self.validators = validators
        self.limiter = CapacityLimiter(concurrency)

    async def hash(self, password: str) -> str:
        """Проверить новый пароль и вычислить хеш вне цикла событий"""

        password = self.normalize(password)
        if not password:
            raise InvalidPassword("Пароль не может быть пустым")

        try:
            for validator in self.validators:
                validator.validate(password)
        except PasswordValidationError as exc:
            raise InvalidPassword(reason=exc.reason) from exc

        return await to_thread.run_sync(
            self.helper.hash, password, limiter=self.limiter
        )

    async def verify(
        self, password: str, hashed_password: str
    ) -> tuple[bool, str | None]:
        """Проверить пароль и при необходимости подготовить обновлённый хеш"""

        return await to_thread.run_sync(
            self.helper.verify_and_update,
            self.normalize(password),
            hashed_password,
            limiter=self.limiter,
        )

    async def dummy_hash(self, password: str) -> None:
        """Выполнить сопоставимую работу при отсутствии пользователя"""

        await to_thread.run_sync(self.helper.hash, password, limiter=self.limiter)

    @staticmethod
    def normalize(password: str) -> str:
        """Нормализовать пароль"""

        return password.strip()
