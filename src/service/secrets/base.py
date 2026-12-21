from abc import ABC, abstractmethod


class DataCipherABC(ABC):
    @abstractmethod
    def encrypt(self, data: bytes, *, context: str) -> str:
        raise NotImplementedError()

    @abstractmethod
    def decrypt(self, value: str, *, context: str) -> bytes:
        raise NotImplementedError()
