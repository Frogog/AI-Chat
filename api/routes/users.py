from fastapi import APIRouter

from database.repositories import UserRepository


router = APIRouter(
    prefix="/api/users",
    tags=["Users"],
)


@router.get("/")
async def get_users():
    users = await UserRepository.get_all()

    return [
        {
            "id": user.id,
            "role_id": user.role_id,
            "username": user.username,
            "created_at": user.created_at,
        }
        for user in users
    ]


@router.get("/{username}")
async def get_user_by_username(username: str):
    user = await UserRepository.get_by_username(username)

    if user is None:
        return {"error": "User not found"}

    return {
        "id": user.id,
        "role_id": user.role_id,
        "username": user.username,
        "created_at": user.created_at,
    }
