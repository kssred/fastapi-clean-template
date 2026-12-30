import unittest
from smtplib import SMTPDataError
from unittest.mock import AsyncMock, patch

from redis.exceptions import RedisError

from src.exceptions import ProjectException
from src.service.auth.exceptions import UserAlreadyExist
from src.service.cache.backend import RedisBackend
from src.service.cache.exceptions import CacheBackendError
from src.service.mail.email.backend import EmailSMTPBackend
from src.service.mail.email.backend.exceptions import EmailBackendError
from src.service.mail.email.service import EmailService
from src.service.mail.exceptions import MailServiceError
from src.service.secrets.exceptions import InvalidEncryptedData
from src.tasks.retry import is_retryable_delivery_error
from src.utils.repository.exceptions import IntegrityError


class ProjectExceptionTests(unittest.TestCase):
    def test_reason(self) -> None:
        """Согласовать reason, args и текст исключения при разных способах создания"""

        for error, reason in (
            (ProjectException(), "Ошибка проекта"),
            (CacheBackendError("Ошибка чтения"), "Ошибка чтения"),
            (CacheBackendError(reason="Ошибка записи"), "Ошибка записи"),
            (CacheBackendError(reason=""), ""),
            (CacheBackendError(), "Ошибка взаимодействия с хранилищем кеша"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(error.reason, reason)
                self.assertEqual(error.args, (reason,))
                self.assertEqual(str(error), reason)

    def test_fields(self) -> None:
        """Сохранить поля ошибки и специальное представление IntegrityError"""

        error = UserAlreadyExist(reason="Email занят", error_fields=["email"])
        self.assertEqual(error.error_fields, ["email"])
        self.assertEqual(error.args, ("Email занят",))
        conflict = IntegrityError(error_info="Key (email)=(test@example.org)")
        self.assertEqual(conflict.error_fields, ["email"])
        self.assertEqual(conflict.args, (conflict.reason,))
        self.assertIn("fields=['email']", str(conflict))

    def test_value_error(self) -> None:
        """Сохранить возможность перехватить ошибку данных через ValueError"""

        error = InvalidEncryptedData()
        self.assertIsInstance(error, ValueError)
        self.assertIsInstance(error, ProjectException)
        self.assertEqual(str(error), error.reason)

    def test_smtp_errors(self) -> None:
        """Скрыть ответ SMTP в reason и сохранить код для решения о повторе"""

        backend = EmailSMTPBackend(use_tls=False, use_ssl=False)
        service = EmailService(backend)
        for code, retry in ((451, True), (550, False)):
            cause = SMTPDataError(code, b"private details")
            with (
                self.subTest(code=code),
                patch("smtplib.SMTP", side_effect=cause),
                self.assertRaises(MailServiceError) as caught,
            ):
                service.send_email("Test", "Test", ["test@example.org"])
            error = caught.exception
            self.assertEqual(error.reason, EmailBackendError.reason)
            self.assertIsInstance(error.__cause__, EmailBackendError)
            assert error.__cause__ is not None
            self.assertIs(error.__cause__.__cause__, cause)
            self.assertEqual(is_retryable_delivery_error(error), retry)


class RedisExceptionTests(unittest.IsolatedAsyncioTestCase):
    async def test_redis_error(self) -> None:
        """Оставить техническое сообщение Redis только в исходном исключении"""

        backend = RedisBackend()
        self.addAsyncCleanup(backend.close)
        cause = RedisError("private connection details")
        with (
            patch.object(backend.client, "get", new=AsyncMock(side_effect=cause)),
            self.assertRaises(CacheBackendError) as caught,
        ):
            await backend.get("key")
        self.assertIs(caught.exception.__cause__, cause)
        self.assertEqual(caught.exception.reason, CacheBackendError.reason)
        self.assertEqual(caught.exception.args, (CacheBackendError.reason,))
