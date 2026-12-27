
from datetime import datetime, timedelta, timezone
from math import radians, sin, cos, sqrt, atan2, ceil

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.cart import validate_dish, get_current_user
from backend.database import SessionLocal
from backend.models import (
    User,
    CartItem,
    Dish,
    Restaurant,
    Order,
    OrderItem,
)

router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"],
)

CONFIRMATION_MINUTES = 10
HIGH_VALUE_LIMIT = 2000
CANCELLATION_MINUTES = 5

DELIVERY_SPEED_KMPH = 25
DELIVERY_BUFFER_MINUTES = 5
FALLBACK_TRAVEL_MINUTES = 30


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def normalize_datetime(value):
    if value and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


# DISTANCE CALCULATION: HAVERSINE FORMULA
def calculate_distance_km(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1 = radians(lat1)
    lon1 = radians(lon1)
    lat2 = radians(lat2)
    lon2 = radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return earth_radius * c


# DELIVERY ETA CALCULATION
def calculate_delivery_eta(user, order_items):
    restaurant_data = {}

    for item in order_items:
        dish = item.dish

        if not dish or not dish.restaurant:
            continue

        restaurant = dish.restaurant

        if restaurant.id not in restaurant_data:
            restaurant_data[restaurant.id] = {
                "restaurant": restaurant,
                "prep_minutes": 0,
            }

        restaurant_data[restaurant.id]["prep_minutes"] = max(
            restaurant_data[restaurant.id]["prep_minutes"],
            dish.prep_minutes or 15,
        )

    if not restaurant_data:
        return {
            "estimated_delivery_minutes": FALLBACK_TRAVEL_MINUTES,
            "eta_method": "approximate_fallback",
            "distance_km": None,
        }

    total_eta = 0
    total_distance = 0
    used_fallback = False

    for data in restaurant_data.values():
        restaurant = data["restaurant"]
        prep_minutes = data["prep_minutes"]

        if (
            user.latitude is not None
            and user.longitude is not None
            and restaurant.lat is not None
            and restaurant.lng is not None
        ):
            distance = calculate_distance_km(
                user.latitude,
                user.longitude,
                restaurant.lat,
                restaurant.lng,
            )

            travel_minutes = ceil(
                (distance / DELIVERY_SPEED_KMPH) * 60
            )

            total_distance += distance

        else:
            # No customer coordinates: use an explicitly
            # approximate travel-time fallback.
            travel_minutes = FALLBACK_TRAVEL_MINUTES
            used_fallback = True

        restaurant_eta = (
            prep_minutes
            + travel_minutes
            + DELIVERY_BUFFER_MINUTES
        )

        # For multiple restaurants, use the longest ETA.
        total_eta = max(total_eta, restaurant_eta)

    return {
        "estimated_delivery_minutes": total_eta,
        "eta_method": (
            "approximate_city_fallback"
            if used_fallback
            else "distance_based"
        ),
        "distance_km": (
            round(total_distance, 2)
            if not used_fallback
            else None
        ),
    }


def order_items_details(order):
    return [
        {
            "dish_id": item.dish_id,
            "dish_name": (
                item.dish.name if item.dish else "Unknown dish"
            ),
            "restaurant_id": (
                item.dish.restaurant_id if item.dish else None
            ),
            "restaurant_name": (
                item.dish.restaurant.name
                if item.dish and item.dish.restaurant
                else None
            ),
            "quantity": item.quantity,
            "unit_price": round(item.unit_price, 2),
            "subtotal": round(
                item.unit_price * item.quantity, 2
            ),
        }
        for item in order.items
    ]


# PREVIEW ORDER
@router.post("/preview")
def preview_order(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cart_items = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id)
        .all()
    )

    if not cart_items:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty.",
        )

    total = 0
    order_items = []
    restaurant_ids = set()

    for cart_item in cart_items:
        dish = (
            db.query(Dish)
            .filter(Dish.id == cart_item.dish_id)
            .first()
        )

        if not dish:
            raise HTTPException(
                status_code=404,
                detail=f"Dish {cart_item.dish_id} not found.",
            )

        validate_dish(dish, user)

        restaurant = (
            db.query(Restaurant)
            .filter(Restaurant.id == dish.restaurant_id)
            .first()
        )

        if not restaurant or not restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name}'s restaurant is currently closed.",
            )

        restaurant_ids.add(restaurant.id)

        total += dish.price * cart_item.quantity

        order_items.append((dish, cart_item.quantity))

    total = round(total, 2)

    if user.budget is not None and total > user.budget:
        raise HTTPException(
            status_code=400,
            detail="Order exceeds your saved budget.",
        )

    now = datetime.now(timezone.utc)

    order = Order(
        user_id=user.id,
        total_amount=total,
        status="PREVIEWED",
        confirmation_expires_at=(
            now + timedelta(minutes=CONFIRMATION_MINUTES)
        ),
    )

    try:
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

        db.flush()

        db.refresh(order)

        eta = calculate_delivery_eta(user, order.items)

        order.estimated_delivery_minutes = (
            eta["estimated_delivery_minutes"]
        )

        order.estimated_delivery_at = (
            now + timedelta(
                minutes=eta["estimated_delivery_minutes"]
            )
        )

        db.commit()
        db.refresh(order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create order preview.",
        )

    return {
        "success": True,
        "message": "Order preview created. Please review and confirm.",
        "order_id": order.id,
        "confirmation_id": order.confirmation_id,
        "status": order.status,
        "items": order_items_details(order),
        "total_amount": round(order.total_amount, 2),
        "budget": user.budget,
        "restaurant_count": len(restaurant_ids),
        "estimated_delivery_minutes": (
            order.estimated_delivery_minutes
        ),
        "estimated_delivery_at": order.estimated_delivery_at,
        "eta_method": eta["eta_method"],
        "distance_km": eta["distance_km"],
        "requires_additional_confirmation": (
            order.total_amount > HIGH_VALUE_LIMIT
        ),
        "confirmation_expires_at": (
            order.confirmation_expires_at
        ),
    }


# PLACE ORDER AFTER EXPLICIT CONFIRMATION
@router.post("/place")
def place_order(
    confirmation_id: str,
    confirm_high_value: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
        raise HTTPException(
            status_code=404,
            detail="Invalid confirmation ID.",
        )

    if order.status != "PREVIEWED":
        raise HTTPException(
            status_code=400,
            detail="This order has already been processed.",
        )

    expiry = normalize_datetime(
        order.confirmation_expires_at
    )

    if not expiry or expiry <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=400,
            detail="Confirmation expired. Please create a new preview.",
        )

    if (
        order.total_amount > HIGH_VALUE_LIMIT
        and not confirm_high_value
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "This order exceeds Rs. 2000. "
                "Please explicitly confirm the high-value order."
            ),
        )

    if user.budget is not None and order.total_amount > user.budget:
        raise HTTPException(
            status_code=400,
            detail="Order exceeds your saved budget.",
        )

    for item in order.items:
        if not item.dish:
            raise HTTPException(
                status_code=400,
                detail="An order dish is no longer available.",
            )

        validate_dish(item.dish, user)

        restaurant = (
            db.query(Restaurant)
            .filter(
                Restaurant.id == item.dish.restaurant_id
            )
            .first()
        )

        if not restaurant or not restaurant.is_open:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{item.dish.name}'s restaurant is currently closed."
                ),
            )

    try:
        now = datetime.now(timezone.utc)

        # Refresh ETA at actual placement time.
        eta = calculate_delivery_eta(user, order.items)

        order.status = "PLACED"
        order.placed_at = now
        order.estimated_delivery_minutes = (
            eta["estimated_delivery_minutes"]
        )
        order.estimated_delivery_at = (
            now + timedelta(
                minutes=eta["estimated_delivery_minutes"]
            )
        )

        db.query(CartItem).filter(
            CartItem.user_id == user.id
        ).delete(synchronize_session=False)

        db.commit()
        db.refresh(order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to place your order. Please try again.",
        )

    return {
        "success": True,
        "message": "Your order has been placed successfully!",
        "order_id": order.id,
        "status": order.status,
        "items": order_items_details(order),
        "total_amount": round(order.total_amount, 2),
        "placed_at": order.placed_at,
        "estimated_delivery_minutes": (
            order.estimated_delivery_minutes
        ),
        "estimated_delivery_at": order.estimated_delivery_at,
        "eta_method": eta["eta_method"],
        "distance_km": eta["distance_km"],
    }


# TRACK ORDER
@router.get("/track/{order_id}")
def track_order(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.user_id == user.id,
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found.",
        )

    return {
        "success": True,
        "order_id": order.id,
        "status": order.status,
        "total_amount": round(order.total_amount, 2),
        "created_at": order.created_at,
        "placed_at": order.placed_at,
        "estimated_delivery_minutes": (
            order.estimated_delivery_minutes
        ),
        "estimated_delivery_at": order.estimated_delivery_at,
        "accepted_at": order.accepted_at,
        "preparing_at": order.preparing_at,
        "out_for_delivery_at": order.out_for_delivery_at,
        "delivered_at": order.delivered_at,
        "items": order_items_details(order),
    }

# ORDER LIFECYCLE SIMULATOR
@router.post("/simulate/{order_id}")
def simulate_order_lifecycle(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
        raise HTTPException(
            status_code=404,
            detail="Order not found.",
        )

    now = datetime.now(timezone.utc)

    transitions = {
        "PLACED": ("ACCEPTED", "accepted_at"),
        "ACCEPTED": ("PREPARING", "preparing_at"),
        "PREPARING": (
            "OUT_FOR_DELIVERY",
            "out_for_delivery_at",
        ),
        "OUT_FOR_DELIVERY": ("DELIVERED", "delivered_at"),
    }

    if order.status not in transitions:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Order cannot advance from status {order.status}."
            ),
        )
    previous_status = order.status
    next_status, timestamp_field = transitions[order.status]

    try:
        order.status = next_status
        setattr(order, timestamp_field, now)

        db.commit()
        db.refresh(order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update order lifecycle.",
        )

    return {
        "success": True,
        "message": f"Order moved to {next_status}.",
        "order_id": order.id,
        "previous_status": previous_status,
        "status": order.status,
        "accepted_at": order.accepted_at,
        "preparing_at": order.preparing_at,
        "out_for_delivery_at": order.out_for_delivery_at,
        "delivered_at": order.delivered_at,
        "estimated_delivery_minutes": (
            order.estimated_delivery_minutes
        ),
        "estimated_delivery_at": order.estimated_delivery_at,
    }


# CANCEL ORDER
@router.post("/cancel/{order_id}")
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
        raise HTTPException(
            status_code=404,
            detail="Order not found.",
        )

    if order.status != "PLACED":
        raise HTTPException(
            status_code=400,
            detail="Only placed orders can be cancelled.",
        )

    placed_at = normalize_datetime(order.placed_at)

    if not placed_at:
        raise HTTPException(
            status_code=400,
            detail="Order placement time is unavailable.",
        )

    elapsed_time = (
        datetime.now(timezone.utc) - placed_at
    )

    if elapsed_time > timedelta(
        minutes=CANCELLATION_MINUTES
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Cancellation window expired. "
                "Orders can only be cancelled within 5 minutes."
            ),
        )

    try:
        order.status = "CANCELLED"

        db.commit()
        db.refresh(order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to cancel this order.",
        )

    return {
        "success": True,
        "message": "Your order has been cancelled.",
        "order_id": order.id,
        "status": order.status,
        "placed_at": order.placed_at,
    }
