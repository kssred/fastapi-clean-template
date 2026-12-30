from src.api.security.transport import TransportABC
from src.service.auth.strategy import StrategyABC
from src.typing import DependencyCallable


class AuthenticationBackend:
    """
    Комбинация стратегии аутентификации и транспорта токена.
    Вместе они воплощают всю логику аутентификации
    """

    name: str
    transport: TransportABC

    def __init__(
        self,
        name: str,
        transport: TransportABC,
        get_strategy: DependencyCallable[StrategyABC],
    ):
        self.name = name
        self.transport = transport
        self.get_strategy = get_strategy
