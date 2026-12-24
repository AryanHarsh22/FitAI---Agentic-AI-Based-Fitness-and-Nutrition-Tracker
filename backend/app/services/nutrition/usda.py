"""USDA FoodData Central nutrition lookup."""
from __future__ import annotations
import logging
from typing import Optional

import httpx

from app.core.config import get_settings
from app.schemas.nutrition import NutritionResult

logger = logging.getLogger(__name__)

# USDA nutrient IDs
_NUTRIENT_IDS = {
    "calories": 1008,
    "protein_g": 1003,
    "carbs_g": 1005,
    "fats_g": 1004,
    "fibre_g": 1079,
}

_BASE_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"


def _extract_nutrient(nutrients: list[dict], nutrient_id: int) -> float:
    """Return the nutrient value for the given USDA nutrient ID, or 0.0 if absent."""
    for n in nutrients:
        if n.get("nutrientId") == nutrient_id:
            return float(n.get("value") or 0.0)
    return 0.0


def _scale(value: float, quantity_g: float) -> float:
    """Scale a per-100g value to the requested quantity."""
    return round(value * quantity_g / 100, 2)


async def search_food(query: str, quantity_g: float) -> Optional[NutritionResult]:
    """Search USDA FoodData Central and return nutrition for the best match.

    All USDA nutrient values are per 100 g; they are scaled to *quantity_g*.
    Returns None if no results are found or the request fails.
    """
    api_key = get_settings().USDA_API_KEY
    if not api_key:
        logger.warning("USDA_API_KEY is not configured — skipping USDA lookup")
        return None

    params = {
        "query": query,
        "api_key": api_key,
        "pageSize": 5,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(_BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        logger.error("USDA API request failed: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected error during USDA lookup: %s", exc)
        return None

    foods = data.get("foods") or []
    if not foods:
        return None

    best = foods[0]
    nutrients: list[dict] = best.get("foodNutrients") or []
    food_name: str = best.get("description") or query

    return NutritionResult(
        food_name=food_name,
        quantity_g=quantity_g,
        calories=_scale(_extract_nutrient(nutrients, _NUTRIENT_IDS["calories"]), quantity_g),
        protein_g=_scale(_extract_nutrient(nutrients, _NUTRIENT_IDS["protein_g"]), quantity_g),
        carbs_g=_scale(_extract_nutrient(nutrients, _NUTRIENT_IDS["carbs_g"]), quantity_g),
        fats_g=_scale(_extract_nutrient(nutrients, _NUTRIENT_IDS["fats_g"]), quantity_g),
        fibre_g=_scale(_extract_nutrient(nutrients, _NUTRIENT_IDS["fibre_g"]), quantity_g),
        source="usda",
    )
