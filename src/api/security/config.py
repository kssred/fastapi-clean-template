from src.api.providers import get_db_strategy
from src.api.security.authenticator import Authenticator
from src.api.security.backend import AuthenticationBackend
from src.api.security.transport import CookieTransport
from src.core.config import settings

cookie_transport = CookieTransport(cookie_max_age=settings.AUTH.SESSION_LIFETIME)

cookie_db_backend = AuthenticationBackend(
    name="cookie_db", transport=cookie_transport, get_strategy=get_db_strategy
)

authenticator = Authenticator([cookie_db_backend])
