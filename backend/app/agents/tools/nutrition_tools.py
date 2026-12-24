"""LangChain tool wrappers for nutrition operations.

All tools query or write the database directly (no HTTP round-trip).
Each tool creates its own SessionLocal session and closes it in a
finally block so it can be called safely outside a FastAPI request context.

``search_food`` checks the local ``food_items`` cache first, then falls back
to USDA and Open Food Facts via the resolver (run synchronously via asyncio).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from langchain_core.tools import tool
from pydantic import BaseModel
from sqlalchemy import func as sa_func

from app.db.session import SessionLocal
from app.models.nutrition import FoodItem, Meal, MealItem, MealType
from app.models.user import NutritionTarget
from app.services.nutrition.resolver import resolve_food

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------

class SearchFoodInput(BaseModel):
    food_name: str
    quantity_g: float = 100.0


class LogMealInput(BaseModel):
    user_id: str
    meal_type: str  # breakfast / lunch / dinner / snack
    items: List[dict]  # [{food_name: str, quantity_g: float}]
    logged_at: Optional[str] = None  # ISO-8601 datetime string; defaults to now


class GetDailyNutritionInput(BaseModel):
    date: str  # YYYY-MM-DD
    user_id: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _scale(per_100g: float, quantity_g: float) -> float:
    return round(per_100g * quantity_g / 100, 2)


def _resolve_sync(food_name: str, quantity_g: float):
    """Run the async resolve_food resolver synchronously.

    Agent tools are synchronous but the resolver uses async HTTP clients.
    When called from within a FastAPI async context there is already a running
    event loop, so asyncio.run() fails.  We work around this by running the
    coroutine in a dedicated thread with its own event loop and its own DB
    session (SQLAlchemy sessions are not thread-safe).

    The resolved result is then cached back into the caller's session so the
    tool can re-fetch the ORM row in its own thread.
    """
    import concurrent.futures

    def _run_in_thread():
        # Each thread needs its own session
        thread_db = SessionLocal()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(resolve_food(food_name, quantity_g, thread_db))
        finally:
            thread_db.close()
            loop.close()
            asyncio.set_event_loop(None)

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_run_in_thread)
            return future.result(timeout=15)
    except Exception as exc:  # noqa: BLE001
        logger.warning("resolve_food failed for '%s': %s", food_name, exc)
        return None


def _daily_summary(db, user_id: str, target_date: date) -> dict:
    """Aggregate consumed nutrition for *user_id* on *target_date*."""
    day_start = datetime(target_date.year, target_date.month, target_date.day, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    totals = (
        db.query(
            sa_func.coalesce(sa_func.sum(MealItem.calories), 0).label("calories"),
            sa_func.coalesce(sa_func.sum(MealItem.protein), 0).label("protein"),
            sa_func.coalesce(sa_func.sum(MealItem.carbs), 0).label("carbs"),
            sa_func.coalesce(sa_func.sum(MealItem.fats), 0).label("fats"),
            sa_func.coalesce(sa_func.sum(MealItem.fibre), 0).label("fibre"),
        )
        .join(Meal, MealItem.meal_id == Meal.id)
        .filter(
            Meal.user_id == user_id,
            Meal.deleted_at.is_(None),
            Meal.logged_at >= day_start,
            Meal.logged_at < day_end,
        )
        .one()
    )

    target = (
        db.query(NutritionTarget)
        .filter(NutritionTarget.user_id == user_id)
        .first()
    )
    calorie_target = float(target.daily_calorie_target) if target else 0.0
    protein_target = float(target.protein_target_g) if target else 0.0
    carbs_target = float(target.carbs_target_g) if target else 0.0
    fats_target = float(target.fats_target_g) if target else 0.0

    calories_consumed = float(totals.calories)
    protein_consumed = float(totals.protein)
    carbs_consumed = float(totals.carbs)
    fats_consumed = float(totals.fats)

    return {
        "date": str(target_date),
        "calories_consumed": calories_consumed,
        "protein_g": protein_consumed,
        "carbs_g": carbs_consumed,
        "fats_g": fats_consumed,
        "fibre_g": float(totals.fibre),
        "calorie_target": calorie_target,
        "protein_target_g": protein_target,
        "carbs_target_g": carbs_target,
        "fats_target_g": fats_target,
        "calories_remaining": calorie_target - calories_consumed,
        "protein_remaining_g": protein_target - protein_consumed,
        "carbs_remaining_g": carbs_target - carbs_consumed,
        "fats_remaining_g": fats_target - fats_consumed,
    }


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@tool
def search_food(food_name: str, quantity_g: float = 100.0) -> dict:
    """Search for a food item and return scaled nutrition data.

    Resolution order: local cache → USDA FoodData Central → Open Food Facts.
    External results are cached locally for future lookups.

    Args:
        food_name: Name of the food to search for.
        quantity_g: Serving size in grams (default 100 g).

    Returns:
        A dict with nutrition fields, or ``{"error": ...}`` if not found anywhere.
    """
    db = SessionLocal()
    try:
        result = _resolve_sync(food_name, quantity_g)
        if result is None:
            return {
                "error": (
                    f"No nutrition data found for '{food_name}' in local cache, "
                    "USDA, or Open Food Facts. Try a simpler or more common name."
                ),
            }
        return {
            "food_name": result.food_name,
            "quantity_g": result.quantity_g,
            "calories": result.calories,
            "protein_g": result.protein_g,
            "carbs_g": result.carbs_g,
            "fats_g": result.fats_g,
            "fibre_g": result.fibre_g,
            "source": result.source,
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def log_meal(
    user_id: str,
    meal_type: str,
    items: List[dict],
    logged_at: Optional[str] = None,
) -> dict:
    """Log a meal for a user by looking up each food item in the local cache.

    Only foods already in the ``food_items`` cache can be logged via this tool.
    Items that cannot be matched are reported in the ``unresolved`` list.

    Args:
        user_id: Firebase UID of the user.
        meal_type: One of breakfast, lunch, dinner, snack.
        items: List of dicts with keys ``food_name`` (str) and ``quantity_g`` (float).
        logged_at: ISO-8601 datetime string; defaults to current UTC time if omitted.

    Returns:
        A dict describing the created meal, or ``{"error": ...}`` on failure.
    """
    db = SessionLocal()
    try:
        # Validate meal type
        try:
            meal_type_enum = MealType(meal_type)
        except ValueError:
            valid = [e.value for e in MealType]
            return {"error": f"Invalid meal_type '{meal_type}'. Must be one of: {valid}."}

        logged_at_dt = (
            datetime.fromisoformat(logged_at) if logged_at else datetime.now(timezone.utc)
        )

        resolved: list[dict] = []
        unresolved: list[str] = []

        for item in items:
            food_name = item.get("food_name", "")
            quantity_g = float(item.get("quantity_g", 100.0))

            # First try local cache
            cached: Optional[FoodItem] = (
                db.query(FoodItem)
                .filter(sa_func.lower(FoodItem.name).contains(food_name.lower()))
                .first()
            )
            if cached is not None:
                resolved.append({"food_item": cached, "quantity_g": quantity_g})
                continue

            # Fall back to external resolver (USDA → OFF), which also caches the result
            ext_result = _resolve_sync(food_name, quantity_g)
            if ext_result is None:
                unresolved.append(food_name)
                continue

            # Re-fetch the now-cached item so we have a proper ORM object
            fresh: Optional[FoodItem] = (
                db.query(FoodItem)
                .filter(sa_func.lower(FoodItem.name).contains(ext_result.food_name.lower()))
                .first()
            )
            if fresh is None:
                unresolved.append(food_name)
                continue
            resolved.append({"food_item": fresh, "quantity_g": quantity_g})

        if not resolved:
            return {
                "error": "Could not resolve any items from the local cache.",
                "unresolved": unresolved,
            }

        meal = Meal(
            user_id=user_id,
            meal_type=meal_type_enum,
            logged_at=logged_at_dt,
        )
        db.add(meal)
        db.flush()

        meal_items: list[MealItem] = []
        for entry in resolved:
            food_item: FoodItem = entry["food_item"]
            qty = entry["quantity_g"]
            factor = Decimal(str(qty)) / Decimal("100")

            mi = MealItem(
                meal_id=meal.id,
                food_item_id=food_item.id,
                food_name=food_item.name,
                quantity_grams=Decimal(str(qty)),
                calories=(food_item.calories_per_100g * factor).quantize(Decimal("0.01")),
                protein=(food_item.protein_per_100g * factor).quantize(Decimal("0.01")),
                carbs=(food_item.carbs_per_100g * factor).quantize(Decimal("0.01")),
                fats=(food_item.fats_per_100g * factor).quantize(Decimal("0.01")),
                fibre=(food_item.fibre_per_100g * factor).quantize(Decimal("0.01")),
            )
            db.add(mi)
            meal_items.append(mi)

        db.commit()
        db.refresh(meal)
        for mi in meal_items:
            db.refresh(mi)

        return {
            "meal_id": str(meal.id),
            "meal_type": meal.meal_type.value,
            "logged_at": meal.logged_at.isoformat(),
            "items": [
                {
                    "food_name": mi.food_name,
                    "quantity_g": float(mi.quantity_grams),
                    "calories": float(mi.calories),
                    "protein_g": float(mi.protein),
                    "carbs_g": float(mi.carbs),
                    "fats_g": float(mi.fats),
                    "fibre_g": float(mi.fibre),
                }
                for mi in meal_items
            ],
            "total_calories": sum(float(mi.calories) for mi in meal_items),
            "total_protein_g": sum(float(mi.protein) for mi in meal_items),
            "total_carbs_g": sum(float(mi.carbs) for mi in meal_items),
            "total_fats_g": sum(float(mi.fats) for mi in meal_items),
            "unresolved": unresolved,
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def get_daily_nutrition(date: str, user_id: str) -> dict:
    """Return a user's calorie and macro totals for a specific date.

    Args:
        date: Date string in YYYY-MM-DD format.
        user_id: Firebase UID of the user.

    Returns:
        A dict with consumed totals, targets, and remaining amounts.
    """
    db = SessionLocal()
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d").date()
        return _daily_summary(db, user_id, target_date)
    except ValueError as exc:
        return {"error": f"Invalid date format: {exc}. Expected YYYY-MM-DD."}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def get_weekly_nutrition(user_id: str) -> dict:
    """Return a user's nutrition totals for today and the preceding 6 days.

    Args:
        user_id: Firebase UID of the user.

    Returns:
        A dict with a ``days`` list (oldest first) of daily nutrition summaries.
    """
    db = SessionLocal()
    try:
        today = datetime.now(timezone.utc).date()
        days = []
        for offset in range(6, -1, -1):  # 6 days ago … today
            d = today - timedelta(days=offset)
            days.append(_daily_summary(db, user_id, d))
        return {"days": days}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()
