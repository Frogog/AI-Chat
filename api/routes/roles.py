from fastapi import APIRouter

from database.repositories import RoleRepository
from api.schemas.role import RoleResponse


router = APIRouter(
    prefix="/api/roles",
    tags=["Roles"],
)


@router.get("/", response_model=list[RoleResponse])
async def get_roles():
    return await RoleRepository.get_all()