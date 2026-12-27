import os
from datetime import datetime, timedelta, timezone

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import (
    User,
    Restaurant,
    Dish,
    CartItem,
    Order,
    OrderItem,
)

mcp = FastMCP(
    "Twiggy Genie",
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "twiggy-genie-mcp-67bo.onrender.com",
            "twiggy-genie-mcp-67bo.onrender.com:*",
        ]
    ),
)
CONFIRMATION_MINUTES = 10
HIGH_VALUE_LIMIT = 2000
CANCELLATION_MINUTES = 5


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def get_user(db: Session, token: str):
    user = db.query(User).filter(User.id == token).first()

    if not user:
        raise ValueError("Invalid authentication token")

    return user


def normalize_datetime(value):
    if value and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def validate_dish(dish: Dish, user: User):
    if not dish:
        raise ValueError("Dish not found")

    diet = (user.diet or "").lower()
    veg_type = (dish.veg_type or "").lower()

    if diet == "veg" and veg_type != "veg":
        raise ValueError(
            "Vegetarian users can only order vegetarian dishes"
        )

    if diet == "jain":
        if veg_type != "veg" or not dish.jain_friendly:
            raise ValueError(
                "This dish is not suitable for Jain users"
            )

    if diet == "eggetarian" and veg_type == "nonveg":
        raise ValueError(
            "Eggetarian users cannot order non-vegetarian dishes"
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
        raise ValueError(
            "Dish contains restricted allergens: "
            + ", ".join(sorted(matched))
        )

    if not dish.restaurant or not dish.restaurant.is_open:
        raise ValueError("Restaurant is currently closed")


def cart_details(db: Session, user: User):
    items = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id)
        .all()
    )

    result = []
    total = 0

    for item in items:
        if not item.dish:
            continue

        subtotal = item.dish.price * item.quantity
        total += subtotal

        result.append({
            "dish_id": item.dish.id,
            "dish_name": item.dish.name,
            "restaurant_id": item.dish.restaurant_id,
            "restaurant_name": (
                item.dish.restaurant.name
                if item.dish.restaurant else None
            ),
            "quantity": item.quantity,
            "unit_price": round(item.dish.price, 2),
            "subtotal": round(subtotal, 2),
        })

    return {
        "items": result,
        "total_items": sum(i["quantity"] for i in result),
        "total_unique_dishes": len(result),
        "total_price": round(total, 2),
        "budget": user.budget,
    }


# --------------------------------------------------
# TOOL 1: SEARCH RESTAURANTS
# --------------------------------------------------


# --------------------------------------------------
# TOOL 1: SEARCH RESTAURANTS
# --------------------------------------------------


@mcp.tool()
def search_restaurants(
    city: str,
    cuisine: str = "",
    min_rating: float = 0.0,
    restaurant_name: str = "",
    max_results: int = 5,
) -> list[dict]:
    """Search restaurants by city, cuisine, rating or restaurant name."""

    db = SessionLocal()

    try:
        city = city.strip()

        if city.lower() in ("bangalore", "bengaluru"):
            city = "Bengaluru"

        query = db.query(Restaurant).filter(
            Restaurant.city.ilike(f"%{city}%")
        )

        if restaurant_name.strip():
            query = query.filter(
                Restaurant.name.ilike(
                    f"%{restaurant_name.strip()}%"
                )
            )

        if cuisine.strip():
            query = query.filter(
                Restaurant.cuisine.ilike(f"%{cuisine.strip()}%")
            )

        if min_rating > 0:
            query = query.filter(
                Restaurant.rating >= min_rating
            )

        restaurants = (
            query
            .order_by(Restaurant.rating.desc())
            .all()
        )

        return [
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "is_open": r.is_open,
                "price_band": r.price_band,
            }
            for r in restaurants
        ]

    finally:
        db.close()



# --------------------------------------------------
# TOOL 2: GET MENU
# --------------------------------------------------




@mcp.tool()
def get_menu(
    restaurant_id: str,
    dish_name: str = "",
    veg_type: str = "",
    max_results: int = 4,
) -> dict:
    """
    Get restaurant dishes sorted by rating.
    Defaults to 4 dishes.
    Use max_results=100 when the user requests the complete menu.
    """

    db = SessionLocal()

    try:
        if max_results < 1 or max_results > 100:
            return {
                "error": "max_results must be between 1 and 100"
            }

        restaurant = (
            db.query(Restaurant)
            .filter(Restaurant.id == restaurant_id)
            .first()
        )

        if not restaurant:
            return {"error": "Restaurant not found"}

        query = db.query(Dish).filter(
            Dish.restaurant_id == restaurant_id
        )

        total_dishes = query.count()

        if dish_name.strip():
            query = query.filter(
                Dish.name.ilike(f"%{dish_name.strip()}%")
            )

        if veg_type.strip():
            query = query.filter(
                Dish.veg_type.ilike(veg_type.strip())
            )

        dishes = (
            query
            .order_by(Dish.rating.desc())
            .limit(max_results)
            .all()
        )

        return {
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "is_open": restaurant.is_open,
            "total_dishes": total_dishes,
            "returned_dishes": len(dishes),
            "menu": [
                {
                    "id": d.id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "allergens": d.allergens,
                    "price": d.price,
                    "rating": d.rating,
                    "spice_level": d.spice_level,
                }
                for d in dishes
            ],
        }

    finally:
        db.close()



# --------------------------------------------------
# TOOL 3: ADD TO CART
# --------------------------------------------------

@mcp.tool()
def add_to_cart(
    token: str,
    dish_id: str,
    quantity: int = 1,
) -> dict:
    """Add a dish to the authenticated user's cart."""

    db = SessionLocal()

    try:
        user = get_user(db, token)

        if quantity < 1 or quantity > 20:
            return {"error": "Quantity must be between 1 and 20"}

        dish = (
            db.query(Dish)
            .filter(Dish.id == dish_id)
            .first()
        )

        if not dish:
            return {"error": "Dish not found"}

        validate_dish(dish, user)

        cart_item = (
            db.query(CartItem)
            .filter(
                CartItem.user_id == user.id,
                CartItem.dish_id == dish_id,
            )
            .first()
        )

        current_total = (
            db.query(CartItem)
            .filter(CartItem.user_id == user.id)
            .join(Dish, CartItem.dish_id == Dish.id)
        )

        current_total = sum(
            item.dish.price * item.quantity
            for item in current_total.all()
        )

        if user.budget is not None and current_total + dish.price * quantity > user.budget:
            return {"error": "Adding this dish exceeds your budget"}

        if cart_item:
            if cart_item.quantity + quantity > 20:
                return {"error": "Maximum quantity per dish is 20"}
            cart_item.quantity += quantity
        else:
            db.add(
                CartItem(
                    user_id=user.id,
                    dish_id=dish.id,
                    quantity=quantity,
                )
            )

        db.commit()

        return {
            "message": "Dish added to cart successfully",
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity_added": quantity,
            "cart": cart_details(db, user),
        }

    except ValueError as e:
        db.rollback()
        return {"error": str(e)}

    finally:
        db.close()


# --------------------------------------------------
# TOOL 4: VIEW CART
# --------------------------------------------------

@mcp.tool()
def view_cart(token: str) -> dict:
    """View items in the authenticated user's cart."""

    db = SessionLocal()

    try:
        user = get_user(db, token)
        return cart_details(db, user)

    except ValueError as e:
        return {"error": str(e)}

    finally:
        db.close()


# --------------------------------------------------
# TOOL 5: PREVIEW ORDER
# --------------------------------------------------

@mcp.tool()
def preview_order(token: str) -> dict:
    """Preview the cart and generate a temporary confirmation ID."""

    db = SessionLocal()

    try:
        user = get_user(db, token)

        cart_items = (
            db.query(CartItem)
            .filter(CartItem.user_id == user.id)
            .all()
        )

        if not cart_items:
            return {"error": "Cart is empty"}

        total = 0
        order_items = []
        restaurant_ids = set()

        for item in cart_items:
            dish = (
                db.query(Dish)
                .filter(Dish.id == item.dish_id)
                .first()
            )

            validate_dish(dish, user)

            restaurant_ids.add(dish.restaurant_id)
            total += dish.price * item.quantity
            order_items.append((dish, item.quantity))

        total = round(total, 2)

        if total > user.budget:
            return {"error": "Order exceeds your budget"}

        order = Order(
            user_id=user.id,
            total_amount=total,
            status="PREVIEWED",
            confirmation_expires_at=(
                datetime.now(timezone.utc)
                + timedelta(minutes=CONFIRMATION_MINUTES)
            ),
        )

        db.add(order)
        db.flush()

        for dish, quantity in order_items:
            db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=dish.id,
                    quantity=quantity,
                    unit_price=dish.price,
                )
            )

        db.commit()
        db.refresh(order)

        return {
            "message": "Order preview created. Confirmation required.",
            "order_id": order.id,
            "confirmation_id": order.confirmation_id,
            "status": order.status,
            "items": [
                {
                    "dish_id": dish.id,
                    "dish_name": dish.name,
                    "quantity": quantity,
                    "unit_price": dish.price,
                    "subtotal": round(dish.price * quantity, 2),
                }
                for dish, quantity in order_items
            ],
            "total_amount": order.total_amount,
            "restaurant_count": len(restaurant_ids),
            "requires_additional_confirmation": (
                order.total_amount > HIGH_VALUE_LIMIT
            ),
            "expires_at": order.confirmation_expires_at.isoformat(),
        }

    except ValueError as e:
        db.rollback()
        return {"error": str(e)}

    finally:
        db.close()


# --------------------------------------------------
# TOOL 6: PLACE ORDER
# --------------------------------------------------

@mcp.tool()
def place_order(
    token: str,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> dict:
    """
    Place an order only after explicit confirmation.
    Orders above Rs. 2000 require confirm_high_value=True.
    """

    db = SessionLocal()

    try:
        user = get_user(db, token)

        order = (
            db.query(Order)
            .filter(
                Order.confirmation_id == confirmation_id,
                Order.user_id == user.id,
            )
            .with_for_update()
            .first()
        )

        if not order:
            return {"error": "Invalid confirmation ID"}

        if order.status != "PREVIEWED":
            return {"error": "This order has already been processed"}

        expiry = normalize_datetime(
            order.confirmation_expires_at
        )

        if not expiry or expiry <= datetime.now(timezone.utc):
            return {
                "error": "Confirmation expired. Please preview again."
            }

        if (
            order.total_amount > HIGH_VALUE_LIMIT
            and not confirm_high_value
        ):
            return {
                "error": (
                    "This order exceeds Rs. 2000. "
                    "Ask the user for explicit confirmation, "
                    "then call place_order with "
                    "confirm_high_value=True."
                )
            }

        if order.total_amount > user.budget:
            return {"error": "Order exceeds your budget"}

        for item in order.items:
            if not item.dish:
                return {"error": "An order dish is no longer available"}

            validate_dish(item.dish, user)

        now = datetime.now(timezone.utc)
        order.status = "PLACED"
        order.placed_at = now

        db.query(CartItem).filter(
            CartItem.user_id == user.id
        ).delete(synchronize_session=False)

        db.commit()
        db.refresh(order)

        return {
            "message": "Order placed successfully",
            "order_id": order.id,
            "status": order.status,
            "total_amount": order.total_amount,
            "placed_at": order.placed_at.isoformat(),
        }

    except ValueError as e:
        db.rollback()
        return {"error": str(e)}

    finally:
        db.close()


# --------------------------------------------------
# TOOL 7: TRACK ORDER
# --------------------------------------------------

@mcp.tool()
def track_order(
    token: str,
    order_id: int,
) -> dict:
    """Track an order belonging to the authenticated user."""

    db = SessionLocal()

    try:
        user = get_user(db, token)

        order = (
            db.query(Order)
            .filter(
                Order.id == order_id,
                Order.user_id == user.id,
            )
            .first()
        )

        if not order:
            return {"error": "Order not found"}

        return {
            "order_id": order.id,
            "status": order.status,
            "total_amount": order.total_amount,
            "created_at": (
                order.created_at.isoformat()
                if order.created_at else None
            ),
            "placed_at": (
                order.placed_at.isoformat()
                if order.placed_at else None
            ),
            "items": [
                {
                    "dish_id": item.dish_id,
                    "dish_name": (
                        item.dish.name if item.dish else "Unknown dish"
                    ),
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "subtotal": round(
                        item.unit_price * item.quantity, 2
                    ),
                }
                for item in order.items
            ],
        }

    except ValueError as e:
        return {"error": str(e)}

    finally:
        db.close()


# --------------------------------------------------
# TOOL 8: CANCEL ORDER
# --------------------------------------------------

@mcp.tool()
def cancel_order(
    token: str,
    order_id: int,
) -> dict:
    """Cancel a placed order within the five-minute window."""

    db = SessionLocal()

    try:
        user = get_user(db, token)

        order = (
            db.query(Order)
            .filter(
                Order.id == order_id,
                Order.user_id == user.id,
            )
            .with_for_update()
            .first()
        )

        if not order:
            return {"error": "Order not found"}

        if order.status != "PLACED":
            return {"error": "Only placed orders can be cancelled"}

        placed_at = normalize_datetime(order.placed_at)

        if not placed_at:
            return {"error": "Order placement time is unavailable"}

        elapsed = datetime.now(timezone.utc) - placed_at

        if elapsed > timedelta(minutes=CANCELLATION_MINUTES):
            return {
                "error": (
                    "Cancellation window expired. "
                    "Only five minutes are allowed."
                )
            }

        order.status = "CANCELLED"

        db.commit()
        db.refresh(order)

        return {
            "message": "Order cancelled successfully",
            "order_id": order.id,
            "status": order.status,
        }

    except ValueError as e:
        db.rollback()
        return {"error": str(e)}

    finally:
        db.close()


# --------------------------------------------------
# SERVER ENTRY POINT
# --------------------------------------------------

# --------------------------------------------------
# SERVER ENTRY POINT
# --------------------------------------------------
app = mcp.streamable_http_app()