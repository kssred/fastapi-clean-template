from datetime import timedelta
from math import isfinite
from struct import Struct
from time import time

from src.service.secrets.cipher import get_aes_cipher

from .base import DataCipherABC
from .exceptions import InvalidEncryptedData, InvalidToken


class TokenGenerator:
    _TIMESTAMPS = Struct("!dd")
    _MAX_TOKEN_LENGTH = 4096

    def __init__(self, cipher: DataCipherABC) -> None:
        self._cipher = cipher

    def make_token(
        self,
        data: bytes,
        *,
        purpose: str,
        ttl: timedelta,
    ) -> str:
        lifetime = ttl.total_seconds()

        if not purpose or lifetime <= 0:
            raise ValueError("Purpose and positive TTL are required")

        issued_at = time()

        payload = self._TIMESTAMPS.pack(issued_at, issued_at + lifetime) + data

        token = self._cipher.encrypt(payload, context=f"token:{purpose}")

        if len(token) > self._MAX_TOKEN_LENGTH:
            raise ValueError("Token слишком большой")

        return token

    def check_token(
        self,
        token: str,
        *,
        purpose: str,
    ) -> bytes:
        if not purpose:
            raise ValueError("Purpose не должен быть пустым")

        try:
            if not isinstance(token, str) or len(token) > self._MAX_TOKEN_LENGTH:
                raise ValueError

            payload = self._cipher.decrypt(token, context=f"token:{purpose}")

            if len(payload) < self._TIMESTAMPS.size:
                raise ValueError

            issued_at, expires_at = self._TIMESTAMPS.unpack_from(payload)

            if not (isfinite(issued_at) and isfinite(expires_at)):
                raise ValueError

            if not issued_at <= time() < expires_at:
                raise ValueError

        except InvalidEncryptedData, ValueError:
            raise InvalidToken from None

        return payload[self._TIMESTAMPS.size :]


def get_token_generator() -> TokenGenerator:
    return TokenGenerator(cipher=get_aes_cipher())
