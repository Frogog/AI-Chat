from fastapi import APIRouter

from database.repositories import RoleRepository


router = APIRouter(
    prefix="/api/roles",
    tags=["Roles"],
)


@router.get("/")
async def get_roles():
    roles = await RoleRepository.get_all()

    return [
        {
            "id": role.id,
            "name": role.name,
        }
        for role in roles
    ]
