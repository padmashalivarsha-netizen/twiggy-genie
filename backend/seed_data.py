
import json
from pathlib import Path

from backend.database import SessionLocal
from backend.models import Restaurant, Dish


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "data"


def load_json(filename):
    file_path = DATA_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_restaurants(db):
    file_path = DATA_DIR / "restaurants.json"

    with open(file_path, "r", encoding="utf-8") as file:
        restaurants = json.load(file)

    for item in restaurants:
        existing = db.query(Restaurant).filter_by(
            id=item["id"]
        ).first()

        if existing:
            for key, value in item.items():
                setattr(existing, key, value)
        else:
            db.add(Restaurant(**item))

    db.commit()
    print(f"Restaurants processed: {len(restaurants)}")


def load_dishes(db):
    dishes = load_json("dishes.json")

    for item in dishes:
        item = item.copy()

        item["allergens"] = ";".join(
            item.get("allergens", [])
        )

        existing = db.query(Dish).filter_by(
            id=item["id"]
        ).first()

        if existing:
            for key, value in item.items():
                setattr(existing, key, value)
        else:
            db.add(Dish(**item))

    db.flush()
    print(f"Dishes processed: {len(dishes)}")


def seed_database():
    db = SessionLocal()

    try:
        load_restaurants(db)
        load_dishes(db)

        db.commit()

        print("Dataset import completed successfully!")

    except Exception as error:
        db.rollback()
        print("Dataset import failed:", error)
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
