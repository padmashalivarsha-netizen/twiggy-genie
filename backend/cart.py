
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import User, Dish, CartItem

router = APIRouter(
    prefix="/api/cart",
    tags=["Cart"]
)

security = HTTPBearer()


# DATABASE CONNECTION
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# USER AUTHENTICATION
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    user = db.query(User).filter(
        User.id == token
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token"
        )

    return user


# DIET AND ALLERGEN VALIDATION
def validate_dish(dish: Dish, user: User):

    diet = (user.diet or "").lower()
    veg_type = (dish.veg_type or "").lower()

    if diet == "veg" and veg_type != "veg":
        raise HTTPException(
            status_code=400,
            detail="Vegetarian users can only order vegetarian dishes"
        )

    if diet == "jain":
        if veg_type != "veg" or not dish.jain_friendly:
            raise HTTPException(
                status_code=400,
                detail="This dish is not suitable for Jain users"
            )

    if diet == "eggetarian" and veg_type == "nonveg":
        raise HTTPException(
            status_code=400,
            detail="Eggetarian users cannot order non-vegetarian dishes"
        )

    user_allergens = {
        a.strip().lower()
        for a in (user.allergens or "").split(";")
        if a.strip()
    }

    dish_allergens = {
        a.strip().lower()
        for a in (dish.allergens or "").split(";")
        if a.strip()
    }

    matched = user_allergens.intersection(dish_allergens)

    if matched:
        raise HTTPException(
            status_code=400,
            detail=(
                "Dish contains your restricted allergens: "
                + ", ".join(sorted(matched))
            )
        )

    if not dish.restaurant or not dish.restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed"
        )


# CART SUMMARY
def get_cart_summary(db: Session, user: User):

    items = db.query(CartItem).filter(
        CartItem.user_id == user.id
    ).all()

    cart = []
    total = 0
    total_quantity = 0

    for item in items:
        dish = item.dish

        if not dish:
            continue

        subtotal = dish.price * item.quantity
        total += subtotal
        total_quantity += item.quantity

        cart.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": dish.restaurant_id,
            "restaurant_name": (
                dish.restaurant.name if dish.restaurant else None
            ),
            "quantity": item.quantity,
            "price": dish.price,
            "subtotal": round(subtotal, 2)
        })

    return {
        "user_id": user.id,
        "total_items": total_quantity,
        "total_unique_dishes": len(cart),
        "total_price": round(total, 2),
        "budget": user.budget,
        "items": cart
    }


# ADD TO CART
@router.post("/add/{dish_id}")
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    if quantity < 1:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be at least 1"
        )

    dish = db.query(Dish).filter(
        Dish.id == dish_id
    ).first()

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    validate_dish(dish, user)

    cart_item = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.dish_id == dish_id
    ).first()

    existing_items = db.query(CartItem).filter(
        CartItem.user_id == user.id
    ).all()

    current_total = sum(
        item.dish.price * item.quantity
        for item in existing_items
        if item.dish
    )

    new_total = current_total + (dish.price * quantity)

    if user.budget is not None and new_total > user.budget:
        raise HTTPException(
        status_code=400,
        detail=f"Adding this dish exceeds your ₹{user.budget} budget"
    )

    if cart_item:
        cart_item.quantity += quantity
    else:
        cart_item = CartItem(
            user_id=user.id,
            dish_id=dish_id,
            quantity=quantity
        )
        db.add(cart_item)

    db.commit()

    return {
        "message": "Dish added to cart successfully",
        "cart": get_cart_summary(db, user)
    }


# VIEW CART
@router.get("/")
def view_cart(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    return get_cart_summary(db, user)


# UPDATE CART QUANTITY
@router.put("/update/{dish_id}")
def update_cart_quantity(
    dish_id: str,
    quantity: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    if quantity < 1:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be at least 1"
        )

    item = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.dish_id == dish_id
    ).first()

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Dish not found in cart"
        )

    validate_dish(item.dish, user)

    existing_items = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.dish_id != dish_id
    ).all()

    new_total = sum(
        existing.dish.price * existing.quantity
        for existing in existing_items
        if existing.dish
    ) + (item.dish.price * quantity)

    if user.budget is not None and new_total > user.budget:
        raise HTTPException(
        status_code=400,
        detail=f"Updated cart exceeds your ₹{user.budget} budget"
    )
    item.quantity = quantity
    db.commit()

    return {
        "message": "Cart quantity updated successfully",
        "cart": get_cart_summary(db, user)
    }


# REMOVE ONE DISH
@router.delete("/remove/{dish_id}")
def remove_from_cart(
    dish_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    item = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.dish_id == dish_id
    ).first()

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Dish not found in cart"
        )

    db.delete(item)
    db.commit()

    return {
        "message": "Dish removed from cart",
        "cart": get_cart_summary(db, user)
    }


# CLEAR COMPLETE CART
@router.delete("/clear")
def clear_cart(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    db.query(CartItem).filter(
        CartItem.user_id == user.id
    ).delete(synchronize_session=False)

    db.commit()

    return {
        "message": "Cart cleared successfully",
        "cart": get_cart_summary(db, user)
    }
