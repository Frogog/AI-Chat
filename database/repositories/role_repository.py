from sqlalchemy import select

from database.models.role import Role
from database.connection import async_session


class RoleRepository:

    @staticmethod
    async def get_all() -> list[Role]:
        async with async_session() as session:
            result = await session.execute(
                select(Role).order_by(Role.id)
            )

            return list(result.scalars().all())

    @staticmethod
    async def get_by_id(role_id: int) -> Role | None:
        async with async_session() as session:
            return await session.get(Role, role_id)
