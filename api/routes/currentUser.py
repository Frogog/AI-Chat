import os
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from dataclasses import dataclass
from database.connection import async_session
from database.models.user import User
from database.models.role import Role
from sqlalchemy import select


bearer_scheme = HTTPBearer()

SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY",
    "CHANGE_THIS_SECRET_KEY_BEFORE_DEPLOYMENT",
)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24


def decode_access_token(token: str) -> int:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Невалидный или истёкший токен",
        )
    return user_id




@dataclass
class CurrentUser:
    id: int
    username: str
    role_id: int
    role: str


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> CurrentUser:
    user_id = decode_access_token(credentials.credentials)

    async with async_session() as session:
        result = await session.execute(
            select(User, Role)
            .join(Role, User.role_id == Role.id)
            .where(User.id == user_id)
        )
        row = result.first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Пользователь не найден",
        )

    user, role = row
    return CurrentUser(
        id=user.id,
        username=user.username,
        role_id=user.role_id,
        role=role.name,
    )