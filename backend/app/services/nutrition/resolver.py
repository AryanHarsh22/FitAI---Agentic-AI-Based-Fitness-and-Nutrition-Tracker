"""Unified food lookup service: local cache → USDA → Open Food Facts."""
from __future__ import annotations
import logging
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.nutrition import FoodItem, FoodSource
from app.schemas.nutrition import NutritionResult
from app.services.nutrition import usda, off

logger = logging.getLogger(__name__)


def _scale(value: float, quantity_g: float) -> float:
    """Scale a per-100g value to the requested quantity."""
    return round(value * quantity_g / 100, 2)


def _per_100g(value: float, quantity_g: float) -> float:
    """Back-calculate a per-100g value from a quantity-scaled value."""
    if quantity_g == 0:
        return 0.0
    return round(value / quantity_g * 100, 4)


def _food_item_to_result(item: FoodItem, quantity_g: float) -> NutritionResult:
    """Build a NutritionResult from a cached FoodItem row, scaled to quantity_g."""
    return NutritionResult(
        food_name=item.name,
        quantity_g=quantity_g,
        calories=_scale(float(item.calories_per_100g), quantity_g),
        protein_g=_scale(float(item.protein_per_100g), quantity_g),
        carbs_g=_scale(float(item.carbs_per_100g), quantity_g),
        fats_g=_scale(float(item.fats_per_100g), quantity_g),
        fibre_g=_scale(float(item.fibre_per_100g), quantity_g),
        source=item.source.value,
    )


def _cache_result(result: NutritionResult, quantity_g: float, db: Session) -> None:
    """Insert a NutritionResult into the food_items cache table.

    Uses an ILIKE check first to avoid duplicate rows for the same food name.
    """
    existing = (
        db.query(FoodItem)
        .filter(func.lower(FoodItem.name) == result.food_name.lower())
        .first()
    )
    if existing:
        return  # already cached — nothing to do

    source_enum = FoodSource(result.source) if result.source in FoodSource._value2member_map_ else FoodSource.custom

    item = FoodItem(
        name=result.food_name,
        source=source_enum,
        calories_per_100g=Decimal(str(_per_100g(result.calories, quantity_g))),
        protein_per_100g=Decimal(str(_per_100g(result.protein_g, quantity_g))),
        carbs_per_100g=Decimal(str(_per_100g(result.carbs_g, quantity_g))),
        fats_per_100g=Decimal(str(_per_100g(result.fats_g, quantity_g))),
        fibre_per_100g=Decimal(str(_per_100g(result.fibre_g, quantity_g))),
    )
    db.add(item)
    try:
        db.commit()
        db.refresh(item)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("Failed to cache food item '%s': %s", result.food_name, exc)


async def resolve_food(
    query: str, quantity_g: float, db: Session
) -> Optional[NutritionResult]:
    """Resolve nutrition data for a food query.

    Resolution order:
    1. Local ``food_items`` table (case-insensitive ILIKE match on name).
    2. USDA FoodData Central — result is cached before returning.
    3. Open Food Facts — result is cached before returning.

    Returns ``None`` if all three sources fail to find a match.
    """
    # 1. Local cache check (ILIKE)
    cached: Optional[FoodItem] = (
        db.query(FoodItem)
        .filter(func.lower(FoodItem.name).contains(query.lower()))
        .first()
    )
    if cached:
        logger.debug("Food cache hit for '%s'", query)
        return _food_item_to_result(cached, quantity_g)

    # 2. USDA lookup
    result = await usda.search_food(query, quantity_g)
    if result is not None:
        logger.debug("USDA hit for '%s'", query)
        _cache_result(result, quantity_g, db)
        return result

    # 3. Open Food Facts fallback
    result = await off.search_food(query, quantity_g)
    if result is not None:
        logger.debug("Open Food Facts hit for '%s'", query)
        _cache_result(result, quantity_g, db)
        return result

    logger.warning("No nutrition data found for '%s'", query)
    return None
