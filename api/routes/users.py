from fastapi import APIRouter, HTTPException

from database.repositories import UserRepository
from api.schemas.user import UserResponse


router = APIRouter(
    prefix="/api/users",
    tags=["Users"],
)


@router.get("/", response_model=list[UserResponse])
async def get_users():
    return await UserRepository.get_all()


@router.get("/{username}", response_model=UserResponse)
async def get_user_by_username(username: str):
    user = await UserRepository.get_by_username(username)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="Пользователь не найден",
        )

    return user