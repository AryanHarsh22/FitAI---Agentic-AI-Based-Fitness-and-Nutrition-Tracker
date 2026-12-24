"""Task 5.5 — resolver.py unit tests.

Tests cover:
- Local cache hit: returns scaled result without calling USDA/OFF
- USDA hit: returns result and caches a new FoodItem row
- USDA hit: skips duplicate cache insert when food already exists
- OFF fallback: called only when USDA returns None; result is cached
- All-fail: returns None and writes no cache row
- Quantity scaling: cached per-100g values round-trip correctly
"""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest

from app.models.nutrition import FoodItem, FoodSource
from app.schemas.nutrition import NutritionResult
from app.services.nutrition.resolver import resolve_food

pytestmark = pytest.mark.asyncio


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_result(
    name: str = "Chicken Breast",
    quantity_g: float = 200.0,
    source: str = "usda",
) -> NutritionResult:
    return NutritionResult(
        food_name=name,
        quantity_g=quantity_g,
        calories=330.0,
        protein_g=62.0,
        carbs_g=0.0,
        fats_g=7.2,
        fibre_g=0.0,
        source=source,
    )


def _seed_food_item(db, name: str = "Chicken Breast") -> FoodItem:
    item = FoodItem(
        name=name,
        source=FoodSource.usda,
        calories_per_100g=Decimal("165.00"),
        protein_per_100g=Decimal("31.00"),
        carbs_per_100g=Decimal("0.00"),
        fats_per_100g=Decimal("3.60"),
        fibre_per_100g=Decimal("0.00"),
    )
    db.add(item)
    db.flush()
    return item


# ── cache-first logic ─────────────────────────────────────────────────────────

async def test_cache_hit_returns_scaled_result(db):
    """When a matching food_item exists locally, resolve_food returns it scaled."""
    _seed_food_item(db, "Chicken Breast")

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock) as mock_usda,
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock) as mock_off,
    ):
        result = await resolve_food("chicken breast", 200.0, db)

    assert result is not None
    assert result.food_name == "Chicken Breast"
    # 165 * 200 / 100 = 330
    assert result.calories == 330.0
    # 31 * 200 / 100 = 62
    assert result.protein_g == 62.0
    assert result.source == "usda"

    # External APIs must NOT be called on a cache hit
    mock_usda.assert_not_called()
    mock_off.assert_not_called()


async def test_cache_hit_case_insensitive(db):
    """Cache lookup is case-insensitive."""
    _seed_food_item(db, "Rice White")

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock) as mock_usda,
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock) as mock_off,
    ):
        result = await resolve_food("RICE WHITE", 100.0, db)

    assert result is not None
    assert result.food_name == "Rice White"
    mock_usda.assert_not_called()
    mock_off.assert_not_called()


# ── USDA path with caching ────────────────────────────────────────────────────

async def test_usda_hit_returns_result(db):
    """When no cache row exists but USDA finds food, the result is returned."""
    usda_result = _make_result("Chicken Breast", 200.0, "usda")

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock, return_value=usda_result),
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock) as mock_off,
    ):
        result = await resolve_food("chicken breast", 200.0, db)

    assert result is not None
    assert result.food_name == "Chicken Breast"
    assert result.calories == 330.0
    assert result.source == "usda"
    mock_off.assert_not_called()


async def test_usda_hit_caches_food_item(db):
    """A USDA result is persisted as a new food_items row."""
    usda_result = _make_result("Brown Rice", 150.0, "usda")

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock, return_value=usda_result),
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock),
    ):
        await resolve_food("brown rice", 150.0, db)

    cached = db.query(FoodItem).filter_by(name="Brown Rice").first()
    assert cached is not None
    assert cached.source == FoodSource.usda
    # Back-calculated per-100g: 330 / 150 * 100 = 220
    assert float(cached.calories_per_100g) == pytest.approx(220.0, rel=1e-3)


async def test_usda_hit_no_duplicate_cache(db):
    """Calling resolve_food twice for the same food inserts only one cache row."""
    usda_result = _make_result("Oats", 100.0, "usda")

    with patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock, return_value=usda_result):
        await resolve_food("oats", 100.0, db)
        await resolve_food("oats", 100.0, db)

    count = db.query(FoodItem).filter_by(name="Oats").count()
    assert count == 1


# ── OFF fallback ──────────────────────────────────────────────────────────────

async def test_off_called_when_usda_fails(db):
    """When USDA returns None, the resolver falls back to Open Food Facts."""
    off_result = _make_result("Tofu", 200.0, "off")

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock, return_value=None),
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock, return_value=off_result),
    ):
        result = await resolve_food("tofu", 200.0, db)

    assert result is not None
    assert result.source == "off"
    assert result.food_name == "Tofu"


async def test_off_hit_caches_food_item(db):
    """A result from Open Food Facts is cached in food_items."""
    off_result = _make_result("Lentils", 100.0, "off")

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock, return_value=None),
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock, return_value=off_result),
    ):
        await resolve_food("lentils", 100.0, db)

    cached = db.query(FoodItem).filter_by(name="Lentils").first()
    assert cached is not None
    assert cached.source == FoodSource.off


# ── all-fail path ─────────────────────────────────────────────────────────────

async def test_returns_none_when_all_sources_fail(db):
    """resolve_food returns None and inserts no rows when all sources fail."""
    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock, return_value=None),
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock, return_value=None),
    ):
        result = await resolve_food("xyz_unknown_food_123", 100.0, db)

    assert result is None
    assert db.query(FoodItem).filter_by(name="xyz_unknown_food_123").count() == 0


# ── quantity scaling ──────────────────────────────────────────────────────────

async def test_quantity_scaling_from_cache(db):
    """Different quantities of the same cached food produce correctly scaled macros."""
    _seed_food_item(db, "Egg")  # 165 kcal / 100g, 31g protein / 100g

    with (
        patch("app.services.nutrition.resolver.usda.search_food", new_callable=AsyncMock),
        patch("app.services.nutrition.resolver.off.search_food", new_callable=AsyncMock),
    ):
        result_50 = await resolve_food("egg", 50.0, db)
        result_300 = await resolve_food("egg", 300.0, db)

    assert result_50 is not None
    assert result_300 is not None
    # 165 * 50 / 100 = 82.5
    assert result_50.calories == pytest.approx(82.5)
    # 165 * 300 / 100 = 495
    assert result_300.calories == pytest.approx(495.0)
