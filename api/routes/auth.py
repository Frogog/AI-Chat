import os
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from database.connection import async_session
from database.models.user import User
from database.models.role import Role


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


# Настройки авторизации
SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY",
    "CHANGE_THIS_SECRET_KEY_BEFORE_DEPLOYMENT",
)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

password_hash = PasswordHash.recommended()


class AuthPayload(BaseModel):
    username: str
    password: str


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expire,
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: AuthPayload):
    username = payload.username.strip()
    password = payload.password

    if len(username) < 3 or len(username) > 50:
        raise HTTPException(
            status_code=400,
            detail="Логин должен содержать от 3 до 50 символов",
        )

    if len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Пароль должен содержать минимум 6 символов",
        )

    async with async_session() as session:

        existing = await session.execute(
            select(User).where(User.username == username)
        )

        if existing.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=409,
                detail="Логин уже занят",
            )

        # Новому пользователю назначается роль HR.
        role_result = await session.execute(
            select(Role).where(Role.name == "HR_specialist")
        )

        role = role_result.scalar_one_or_none()

        if role is None:
            raise HTTPException(
                status_code=500,
                detail="В базе данных не найдена роль HR",
            )

        user = User(
            username=username,
            password_hash=hash_password(password),
            role_id=role.id,
        )

        session.add(user)

        try:
            await session.commit()
            await session.refresh(user)

        except IntegrityError:
            await session.rollback()

            raise HTTPException(
                status_code=409,
                detail="Логин уже занят",
            )

        return {
            "id": user.id,
            "username": user.username,
        }


@router.post("/login")
async def login(payload: AuthPayload):
    username = payload.username.strip()

    async with async_session() as session:

        result = await session.execute(
            select(User, Role)
            .join(Role, User.role_id == Role.id)
            .where(User.username == username)
        )

        row = result.first()

        if row is None:
            raise HTTPException(
                status_code=401,
                detail="Неверный логин или пароль",
            )

        user, role = row

        if not verify_password(
            payload.password,
            user.password_hash,
        ):
            raise HTTPException(
                status_code=401,
                detail="Неверный логин или пароль",
            )

        token = create_access_token(user.id)

        return {
            "token": token,
            "user": {
                "id": user.id,
                "username": user.username,
                "role_id": user.role_id,
                "role": role.name,
            },
        }