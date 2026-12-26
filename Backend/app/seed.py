"""Repeatable, idempotent importer for the Twiggy Genie dataset (v1).

Reads restaurants.json (120) and dishes.json (3,000) directly from the workspace
without modifying IDs (R001..R120, D0001..D3000).
"""

import json
from pathlib import Path
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import Dish, Restaurant
from app.services.safety import normalize_allergens


def seed_database(db: Session, dataset_dir: Path | None = None) -> dict:
    settings = get_settings()
    ds_dir = dataset_dir or settings.resolved_dataset_dir
    restaurants_file = ds_dir / "restaurants.json"
    dishes_file = ds_dir / "dishes.json"

    if not restaurants_file.exists() or not dishes_file.exists():
        raise FileNotFoundError(
            f"Dataset files not found in {ds_dir}. Expected restaurants.json and dishes.json."
        )

    with restaurants_file.open("r", encoding="utf-8") as f:
        restaurants_data = json.load(f)
    with dishes_file.open("r", encoding="utf-8") as f:
        dishes_data = json.load(f)

    r_inserted = 0
    r_updated = 0
    for row in restaurants_data:
        existing = db.get(Restaurant, row["id"])
        if existing:
            existing.name = row["name"]
            existing.city = row["city"]
            existing.cuisine = row["cuisine"]
            existing.description = row.get("description", "")
            existing.lat = float(row["lat"])
            existing.lng = float(row["lng"])
            existing.rating = float(row.get("rating", 4.0))
            existing.open_hours = row.get("open_hours", "10:00-23:00")
            existing.is_open = bool(row.get("is_open", True))
            existing.price_band = int(row.get("price_band", 2))
            r_updated += 1
        else:
            db.add(
                Restaurant(
                    id=row["id"],
                    name=row["name"],
                    city=row["city"],
                    cuisine=row["cuisine"],
                    description=row.get("description", ""),
                    lat=float(row["lat"]),
                    lng=float(row["lng"]),
                    rating=float(row.get("rating", 4.0)),
                    open_hours=row.get("open_hours", "10:00-23:00"),
                    is_open=bool(row.get("is_open", True)),
                    price_band=int(row.get("price_band", 2)),
                )
            )
            r_inserted += 1

    db.flush()

    d_inserted = 0
    d_updated = 0
    for row in dishes_data:
        allergens = normalize_allergens(row.get("allergens", []))
        existing = db.get(Dish, row["id"])
        if existing:
            existing.restaurant_id = row["restaurant_id"]
            existing.name = row["name"]
            existing.veg_type = row["veg_type"]
            existing.jain_friendly = bool(row.get("jain_friendly", False))
            existing.spice_level = int(row.get("spice_level", 1))
            existing.allergens = allergens
            existing.price = float(row["price"])
            existing.prep_minutes = int(row.get("prep_minutes", 15))
            existing.rating = float(row.get("rating", 4.0))
            d_updated += 1
        else:
            db.add(
                Dish(
                    id=row["id"],
                    restaurant_id=row["restaurant_id"],
                    name=row["name"],
                    veg_type=row["veg_type"],
                    jain_friendly=bool(row.get("jain_friendly", False)),
                    spice_level=int(row.get("spice_level", 1)),
                    allergens=allergens,
                    price=float(row["price"]),
                    prep_minutes=int(row.get("prep_minutes", 15)),
                    rating=float(row.get("rating", 4.0)),
                )
            )
            d_inserted += 1

    db.commit()
    return {
        "restaurants_inserted": r_inserted,
        "restaurants_updated": r_updated,
        "restaurants_total": len(restaurants_data),
        "dishes_inserted": d_inserted,
        "dishes_updated": d_updated,
        "dishes_total": len(dishes_data),
    }


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        summary = seed_database(db)
    print(f"Seed complete: {summary}")


if __name__ == "__main__":
    main()
