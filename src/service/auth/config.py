from src.core.config import settings
from src.service.auth.authenticator import Authenticator
from src.service.auth.backend import AuthenticationBackend
from src.service.auth.strategy import DatabaseStrategy
from src.service.auth.transport import CookieTransport

cookie_transport = CookieTransport(cookie_max_age=settings.AUTH.SESSION_LIFETIME)


def get_db_strategy() -> DatabaseStrategy:
    return DatabaseStrategy()


cookie_db_backend = AuthenticationBackend(
    name="cookie_db", transport=cookie_transport, get_strategy=get_db_strategy
)

authenticator = Authenticator([cookie_db_backend])
