
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Literal

from backend.database import SessionLocal
from backend.models import User

router = APIRouter(
    prefix="/api/eval",
    tags=["Authentication"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class TokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: float | None = None


@router.post("/token")
def create_token(
    profile: TokenRequest,
    db: Session = Depends(get_db)
):
    if profile.budget is not None and profile.budget <= 0:
        raise HTTPException(
            status_code=400,
            detail="Budget must be greater than zero"
        )

    user = User(
        diet=profile.diet,
        allergens=";".join(profile.allergens),
        city=profile.city,
        budget=profile.budget
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "token": user.id
    }
