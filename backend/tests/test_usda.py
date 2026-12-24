"""Unit tests for USDA FoodData Central nutrition lookup (usda.py)."""
from __future__ import annotations

import pytest
import respx
import httpx
from unittest.mock import patch

from app.services.nutrition.usda import search_food
from app.schemas.nutrition import NutritionResult

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"

# A realistic USDA API response with per-100g values for all 5 tracked nutrients.
# Nutrient IDs: calories=1008, protein=1003, carbs=1005, fats=1004, fibre=1079
_FAKE_USDA_PAYLOAD = {
    "foods": [
        {
            "fdcId": 123456,
            "description": "Chicken breast, cooked",
            "foodNutrients": [
                {"nutrientId": 1008, "value": 165.0},   # calories  (kcal)
                {"nutrientId": 1003, "value": 31.0},    # protein   (g)
                {"nutrientId": 1005, "value": 0.0},     # carbs     (g)
                {"nutrientId": 1004, "value": 3.6},     # fats      (g)
                {"nutrientId": 1079, "value": 0.0},     # fibre     (g)
            ],
        }
    ]
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_search_food_scales_nutrients_correctly():
    """Mock a USDA response and verify values are scaled for the requested quantity."""
    # Patch settings so a key is present without hitting the real env.
    with patch("app.services.nutrition.usda.get_settings") as mock_settings:
        mock_settings.return_value.USDA_API_KEY = "test-key"

        # Register the mock route (match only the base URL; params are ignored).
        respx.get(_USDA_SEARCH_URL).mock(
            return_value=httpx.Response(200, json=_FAKE_USDA_PAYLOAD)
        )

        result = await search_food("chicken breast", 200.0)

    assert isinstance(result, NutritionResult)
    assert result.food_name == "Chicken breast, cooked"
    assert result.quantity_g == 200.0
    assert result.source == "usda"

    # 200 g is 2× the per-100g values.
    assert result.calories == round(165.0 * 200 / 100, 2)   # 330.0
    assert result.protein_g == round(31.0  * 200 / 100, 2)  # 62.0
    assert result.carbs_g   == round(0.0   * 200 / 100, 2)  # 0.0
    assert result.fats_g    == round(3.6   * 200 / 100, 2)  # 7.2
    assert result.fibre_g   == round(0.0   * 200 / 100, 2)  # 0.0


@pytest.mark.asyncio
@respx.mock
async def test_search_food_returns_none_on_empty_foods():
    """search_food should return None when the API returns an empty foods list."""
    with patch("app.services.nutrition.usda.get_settings") as mock_settings:
        mock_settings.return_value.USDA_API_KEY = "test-key"

        respx.get(_USDA_SEARCH_URL).mock(
            return_value=httpx.Response(200, json={"foods": []})
        )

        result = await search_food("nonexistent food xyz", 100.0)

    assert result is None


@pytest.mark.asyncio
@respx.mock
async def test_search_food_returns_none_on_http_error():
    """search_food should return None (not raise) when an HTTPError is raised."""
    with patch("app.services.nutrition.usda.get_settings") as mock_settings:
        mock_settings.return_value.USDA_API_KEY = "test-key"

        respx.get(_USDA_SEARCH_URL).mock(side_effect=httpx.HTTPError("connection failed"))

        result = await search_food("chicken breast", 100.0)

    assert result is None
