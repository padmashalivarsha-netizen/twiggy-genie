

from fastapi import APIRouter

router = APIRouter(
    prefix="/api/preferences",
    tags=["Preferences"]
)


@router.get("/")
def get_preferences():
    return {
        "message": "Preferences endpoint is available.",
        "success": True
    }
