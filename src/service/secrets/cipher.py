from base64 import b64decode, urlsafe_b64encode
from binascii import Error as Base64Error
from secrets import token_bytes

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCMSIV

from src.core.config import settings
from src.utils.enums import BytesTo

from .base import DataCipherABC
from .exceptions import InvalidEncryptedData


class AESDataCipher(DataCipherABC):
    _HEADER = b"ENC\x01"
    _NONCE_SIZE = 12
    _TAG_SIZE = 16

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("AES-256-GCM-SIV требует 32-байтного ключа")

        self._cipher = AESGCMSIV(key)

        self._max_data_size = BytesTo.ONE_MB * 15
        self._overhead = len(self._HEADER) + self._NONCE_SIZE + self._TAG_SIZE
        self._max_encoded_size = 4 * ((self._max_data_size + self._overhead + 2) // 3)

    def encrypt(self, data: bytes, *, context: str) -> str:
        if len(data) > self._max_data_size:
            raise ValueError("Данные слишком большие")

        nonce = token_bytes(self._NONCE_SIZE)

        ciphertext = self._cipher.encrypt(
            nonce,
            data,
            self._aad(context),
        )

        return self._encode(self._HEADER + nonce + ciphertext)

    def decrypt(self, value: str, *, context: str) -> bytes:
        aad = self._aad(context)

        try:
            if not isinstance(value, str) or len(value) > self._max_encoded_size:
                raise ValueError

            raw = b64decode(
                # Добавляем недостающие "=": от 0 до 3 символов.
                value + "=" * (-len(value) % 4),
                altchars=b"-_",
                validate=True,
            )

            if not (
                self._overhead <= len(raw) <= self._max_data_size + self._overhead
            ) or not raw.startswith(self._HEADER):
                raise ValueError

            offset = len(self._HEADER)

            nonce = raw[offset : offset + self._NONCE_SIZE]
            ciphertext = raw[offset + self._NONCE_SIZE :]

            return self._cipher.decrypt(nonce, ciphertext, aad)

        except InvalidTag, ValueError, Base64Error:
            raise InvalidEncryptedData("Невалидные зашифрованные данные") from None

    @classmethod
    def _aad(cls, context: str) -> bytes:
        if not context:
            raise ValueError("Context не должен быть пустым")

        return cls._HEADER + context.encode("utf-8")

    @staticmethod
    def _encode(data: bytes) -> str:
        return urlsafe_b64encode(data).decode("ascii").rstrip("=")


def get_aes_cipher() -> AESDataCipher:
    return AESDataCipher(bytes.fromhex(settings.AUTH.TOKEN_ENCRYPTION_KEY))
