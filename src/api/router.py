from fastapi import APIRouter

from .endpoints import user
from .endpoints.auth import auth, email, password

router = APIRouter()

router.include_router(auth.router, prefix="/auth", tags=["auth"])

router.include_router(email.router, prefix="/user/email", tags=["user"])
router.include_router(password.router, prefix="/user/password", tags=["user"])
router.include_router(user.router, prefix="/user/profile", tags=["user"])
