import threading
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, Mock
from uuid import uuid4

import httpx
from fastapi import FastAPI
from pydantic import HttpUrl

from src.api.handlers import register_exception_handlers
from src.api.providers import get_auth_service, get_password_service, get_user_service
from src.api.router import router
from src.schemas.user import (
    UserCreateSchema,
    UserPasswordChangeSchema,
    UserUpdateSchema,
)
from src.service.auth.exceptions import (
    InvalidCredentials,
    InvalidFrontendURL,
    InvalidPassword,
    PasswordMatch,
    UserAlreadyExist,
    UserNotExist,
)
from src.service.auth.login import AuthService
from src.service.auth.passwords import PasswordService
from src.service.auth.policy import PasswordPolicy
from src.service.auth.service import UserService
from src.service.auth.verificator import EmailVerificationService
from src.service.tasks import TaskEnqueueError
from src.utils.repository.exceptions import (
    IntegrityError,
    NoResultFound,
    RepositoryException,
)


class AuthTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        """Подготовить сервисы без внешних подключений"""

        self.uow = MagicMock()
        self.uow.users = AsyncMock()
        self.uow.password_resets = AsyncMock()
        self.uow.user_sessions = AsyncMock()
        self.uow.commit = AsyncMock()
        self.uow.rollback = AsyncMock()
        self.helper = Mock()
        self.helper.hash.return_value = "hashed"
        self.helper.verify_and_update.return_value = (True, None)
        self.policy = PasswordPolicy(self.helper, [], 2)
        self.users = UserService(self.uow, self.policy)
        self.user = Mock(
            id=uuid4(),
            email="user@example.com",
            hashed_password="old",
            is_active=True,
            is_verified=True,
        )
        self.uow.users.get_by_id.return_value = self.user
        self.uow.users.get.return_value = self.user
        self.auth = AuthService(self.users, self.uow, self.policy)
        self.queue = AsyncMock()
        self.link = "https://app.example.com/reset?lang=ru#form"
        self.passwords = PasswordService(
            self.uow,
            self.users,
            self.policy,
            self.queue,
            [HttpUrl(self.link)],
            timedelta(minutes=15),
        )

    async def test_repository_failure(self) -> None:
        """Отличать отсутствие пользователя от сбоя хранилища"""

        self.uow.users.get.side_effect = NoResultFound
        with self.assertRaises(UserNotExist):
            await self.users.get_by_email(self.user.email)
        self.uow.users.get.side_effect = RepositoryException
        with self.assertRaises(RepositoryException):
            await self.auth.authenticate(self.user.email, "secret")

    async def test_change_email(self) -> None:
        """Погасить ссылку и снять подтверждение только при реальной смене адреса"""

        await self.users.update(
            self.user.id, UserUpdateSchema(email="USER@example.com")
        )
        self.uow.users.update.assert_not_awaited()
        self.uow.password_resets.bulk_delete_by_filter.assert_not_awaited()
        await self.users.update(
            self.user.id, UserUpdateSchema(email="Other@example.com")
        )
        self.uow.users.update.assert_awaited_once_with(
            self.user.id, {"email": "other@example.com", "is_verified": False}
        )
        self.uow.password_resets.bulk_delete_by_filter.assert_awaited_once_with(
            user_id=self.user.id
        )
        self.uow.commit.assert_awaited_once()

    async def test_email_conflict(self) -> None:
        """Учитывать неподтверждённые адреса при конфликте уникальности"""

        self.uow.users.update.side_effect = IntegrityError(error_info="Key (email)=(a)")
        self.uow.users.exists.return_value = True
        with self.assertRaises(UserAlreadyExist):
            await self.users.update(
                self.user.id, UserUpdateSchema(email="Other@example.com")
            )
        self.uow.users.exists.assert_awaited_once_with(email="other@example.com")
        self.uow.commit.assert_not_awaited()

    async def test_passwords(self) -> None:
        """Одинаково обрабатывать пробелы во всех четырёх сценариях"""

        await self.users.create(
            UserCreateSchema(email=self.user.email, password=" pass ")
        )
        self.helper.hash.assert_called_with("pass")
        await self.auth.authenticate(self.user.email, " pass ")
        self.helper.verify_and_update.assert_called_with("pass", "old")
        with self.assertRaises(PasswordMatch):
            await self.passwords.change_password(
                self.user,
                UserPasswordChangeSchema(old_password="pass", new_password=" pass "),
            )
        await self.passwords.change_password(
            self.user,
            UserPasswordChangeSchema(old_password=" pass ", new_password=" new "),
        )
        self.helper.verify_and_update.assert_called_with("pass", "old")
        self.helper.hash.assert_called_with("new")
        self.uow.password_resets.consume.return_value = self.user.id
        await self.passwords.reset_password("token", " reset ")
        self.helper.hash.assert_called_with("reset")
        with self.assertRaises(InvalidPassword):
            await self.passwords.reset_password("token", "  ")

    async def test_invalid_login(self) -> None:
        """Не выдавать токены при неверном пароле"""

        self.helper.verify_and_update.return_value = (False, None)
        strategy = AsyncMock()
        with self.assertRaises(InvalidCredentials):
            await self.auth.login(self.user.email, "pass", strategy, None)
        strategy.write_token.assert_not_awaited()

    async def test_thread(self) -> None:
        """Выполнять хеширование вне потока цикла событий"""

        self.helper.hash.side_effect = lambda _: str(threading.get_ident())
        self.assertNotEqual(await self.policy.hash("test"), str(threading.get_ident()))

    async def test_frontend_url(self) -> None:
        """Проверять адрес до выпуска токена и разделять назначения ссылок"""

        verification = EmailVerificationService(
            self.uow,
            Mock(),
            self.queue,
            [HttpUrl("https://app.example.com/verify")],
            timedelta(hours=1),
        )
        self.user.is_verified = False
        with self.assertRaises(InvalidFrontendURL):
            await verification.verify_email_request(self.user, self.link)
        for url in [
            "https://other.example.com/reset",
            "https://app.example.com/reset",
            "http://app.example.com/reset?lang=ru#form",
        ]:
            with self.assertRaises(InvalidFrontendURL):
                await self.passwords.reset_password_request(self.user.email, url)
        self.uow.users.get.assert_not_awaited()
        self.queue.create_task.assert_not_awaited()
        await self.passwords.reset_password_request(self.user.email, self.link)
        body = self.queue.create_task.await_args.kwargs["body"]
        self.assertIn("reset?lang=ru&token=", body)
        self.assertIn("#form", body)

    async def test_http_errors(self) -> None:
        """Проверить HTTP-коды и отсутствие технических подробностей в ответах"""

        app = FastAPI()
        app.include_router(router)
        register_exception_handlers(app)
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_password_service] = lambda: self.passwords
        app.dependency_overrides[get_user_service] = lambda: self.users
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/auth/register", json={"email": self.user.email, "password": " "}
            )
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["detail"]["error_fields"], ["password"])
            self.queue.create_task.side_effect = TaskEnqueueError
            response = await client.post(
                "/user/password/reset",
                json={"email": self.user.email, "frontend_url": self.link},
            )
            self.assertEqual(response.status_code, 503)
            self.uow.users.get.side_effect = RepositoryException("internal")
            response = await client.post(
                "/auth/login", data={"username": self.user.email, "password": "pass"}
            )
            self.assertEqual(response.status_code, 500)
            self.assertNotIn("internal", response.text)
