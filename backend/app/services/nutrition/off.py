"""Open Food Facts fallback nutrition lookup."""
from __future__ import annotations
import logging
from typing import Optional

import httpx

from app.schemas.nutrition import NutritionResult

logger = logging.getLogger(__name__)

_BASE_URL = "https://world.openfoodfacts.org/cgi/search.pl"


def _get(nutriments: dict, key: str) -> float:
    """Return a nutriments value as float, defaulting to 0.0 if absent or null."""
    return float(nutriments.get(key) or 0.0)


def _scale(value: float, quantity_g: float) -> float:
    """Scale a per-100g value to the requested quantity."""
    return round(value * quantity_g / 100, 2)


async def search_food(query: str, quantity_g: float) -> Optional[NutritionResult]:
    """Search Open Food Facts and return nutrition for the best match.

    Nutriment values in the API response are per 100 g; they are scaled to
    *quantity_g* before being returned.  Returns None if no usable results
    are found, nutriments are missing, or any network/parse error occurs.
    """
    params = {
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 5,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(_BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        logger.error("Open Food Facts request failed: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected error during Open Food Facts lookup: %s", exc)
        return None

    products = data.get("products") or []
    if not products:
        return None

    # Walk through products and use the first one that has nutriments
    for product in products:
        nutriments = product.get("nutriments")
        if not nutriments:
            continue

        food_name: str = (
            product.get("product_name")
            or product.get("product_name_en")
            or query
        )

        return NutritionResult(
            food_name=food_name,
            quantity_g=quantity_g,
            calories=_scale(_get(nutriments, "energy-kcal_100g"), quantity_g),
            protein_g=_scale(_get(nutriments, "proteins_100g"), quantity_g),
            carbs_g=_scale(_get(nutriments, "carbohydrates_100g"), quantity_g),
            fats_g=_scale(_get(nutriments, "fat_100g"), quantity_g),
            fibre_g=_scale(_get(nutriments, "fiber_100g"), quantity_g),
            source="off",
        )

    # All products lacked nutriments
    return None
