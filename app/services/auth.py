import asyncio
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import settings
from app.domain_errors import AuthenticationError
from app.models import User
from app.repositories.users import UserRepository

password_hasher = PasswordHasher()


class AuthService:
    def __init__(self, users: UserRepository):
        self.users = users

    async def login(self, username: str, password: str) -> str:
        user = await self.users.find_by_username(username)
        if user is None:
            raise AuthenticationError("Неверный логин или пароль")

        try:
            await asyncio.to_thread(password_hasher.verify, user.password_hash, password)
        except (VerificationError, InvalidHashError):
            raise AuthenticationError("Неверный логин или пароль") from None

        now = datetime.now(timezone.utc)
        payload = {
            "sub": str(user.id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_access_token_minutes),
        }
        return jwt.encode(
            payload,
            settings.jwt_secret.get_secret_value(),
            algorithm="HS256",
        )

    async def authenticate(self, token: str) -> User:
        try:
            payload = jwt.decode(
                token,
                settings.jwt_secret.get_secret_value(),
                algorithms=["HS256"],
                options={"require": ["sub", "exp"]},
            )
            user_id = int(payload["sub"])
            if not 1 <= user_id <= 2**63 - 1:
                raise ValueError
        except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
            raise AuthenticationError("Недействительный токен") from None

        user = await self.users.find_by_id(user_id)
        if user is None:
            raise AuthenticationError("Пользователь не найден")
        return user
