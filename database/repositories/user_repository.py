from sqlalchemy import select

from database.connection import async_session
from database.models import User


class UserRepository:

    @staticmethod
    async def get_all() -> list[User]:
        async with async_session() as session:
            result = await session.execute(
                select(User).order_by(User.id)
            )

            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(user_id: int) -> User | None:
        async with async_session() as session:
            return await session.get(User, user_id)

    @staticmethod
    async def get_by_username(username: str) -> User | None:
        async with async_session() as session:
            result = await session.execute(
                select(User).where(User.username == username)
            )

            return result.scalar_one_or_none()

    @staticmethod
    async def get_ids_by_role(role_id: int) -> list[int]:
        async with async_session() as session:
            result = await session.execute(
                select(User.id).where(User.role_id == role_id)
            )

            return list(result.scalars().all())
