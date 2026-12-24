"""Task 6.7 — Integration tests for core Task 6 nutrition API scenarios.

These tests use:
- TestClient with the real FastAPI app
- Overridden `get_db` dependency (transactional test session from conftest)
- Overridden `get_current_user` dependency (no Firebase round-trip)
- Mocked `resolve_food` to return deterministic nutrition values without
  hitting external APIs or requiring a seeded food_items cache
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.firebase import get_current_user
from app.db.session import get_db
from app.main import app
from app.models.nutrition import FoodItem, FoodSource, Meal, MealItem, MealType
from app.schemas.nutrition import NutritionResult

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TEST_UID = "nutrition_api_integration_uid"

# Two distinct food fixtures with known nutrition per 100 g
FOOD_A_NUTRITION = NutritionResult(
    food_name="Chicken Breast",
    quantity_g=150.0,
    calories=247.5,   # 165 kcal/100g × 1.5
    protein_g=46.5,   # 31 g/100g × 1.5
    carbs_g=0.0,
    fats_g=5.4,       # 3.6 g/100g × 1.5
    fibre_g=0.0,
    source="custom",
)

FOOD_B_NUTRITION = NutritionResult(
    food_name="Brown Rice",
    quantity_g=200.0,
    calories=360.0,   # 180 kcal/100g × 2
    protein_g=7.0,    # 3.5 g/100g × 2
    carbs_g=76.0,     # 38 g/100g × 2
    fats_g=2.8,       # 1.4 g/100g × 2
    fibre_g=6.4,      # 3.2 g/100g × 2
    source="custom",
)

# ---------------------------------------------------------------------------
# Shared auth / dependency helpers
# ---------------------------------------------------------------------------

def _fake_user() -> dict:
    """Replacement for get_current_user — returns a minimal decoded-token dict."""
    return {"uid": TEST_UID, "email": f"{TEST_UID}@test.com"}


def _override_auth_and_db(db_session):
    """Install both dependency overrides; caller must call clear() after."""
    app.dependency_overrides[get_current_user] = _fake_user
    app.dependency_overrides[get_db] = lambda: db_session


def _clear_overrides():
    app.dependency_overrides.clear()


client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Helper: seed a FoodItem so the resolver's DB cache hit works post-mock
# ---------------------------------------------------------------------------

def _seed_food_item(db, nutrition: NutritionResult) -> FoodItem:
    """Insert a FoodItem row that matches what the mocked resolver returns."""
    qty = nutrition.quantity_g
    fi = FoodItem(
        name=nutrition.food_name,
        source=FoodSource.custom,
        calories_per_100g=Decimal(str(round(nutrition.calories / qty * 100, 4))),
        protein_per_100g=Decimal(str(round(nutrition.protein_g / qty * 100, 4))),
        carbs_per_100g=Decimal(str(round(nutrition.carbs_g / qty * 100, 4))),
        fats_per_100g=Decimal(str(round(nutrition.fats_g / qty * 100, 4))),
        fibre_per_100g=Decimal(str(round(nutrition.fibre_g / qty * 100, 4))),
    )
    db.add(fi)
    db.flush()
    return fi


# ---------------------------------------------------------------------------
# 1. test_log_meal_creates_correct_macros
# ---------------------------------------------------------------------------

class TestLogMealCreatesMacros:
    """POST /api/meals with one item — resolver returns known values, response matches."""

    def test_log_meal_creates_correct_macros(self, db):
        _seed_food_item(db, FOOD_A_NUTRITION)
        db.flush()

        _override_auth_and_db(db)
        try:
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_A_NUTRITION),
            ):
                r = client.post(
                    "/api/meals",
                    json={
                        "meal_type": "lunch",
                        "items": [
                            {"food_name": "Chicken Breast", "quantity_g": 150.0}
                        ],
                    },
                )
        finally:
            _clear_overrides()

        assert r.status_code == 201
        data = r.json()
        assert data["meal_type"] == "lunch"
        assert len(data["items"]) == 1

        item = data["items"][0]
        assert item["food_name"] == "Chicken Breast"
        assert item["quantity_g"] == pytest.approx(150.0)
        assert item["calories"] == pytest.approx(FOOD_A_NUTRITION.calories, rel=1e-2)
        assert item["protein_g"] == pytest.approx(FOOD_A_NUTRITION.protein_g, rel=1e-2)
        assert item["carbs_g"] == pytest.approx(FOOD_A_NUTRITION.carbs_g, abs=0.1)
        assert item["fats_g"] == pytest.approx(FOOD_A_NUTRITION.fats_g, rel=1e-2)
        assert item["fibre_g"] == pytest.approx(FOOD_A_NUTRITION.fibre_g, abs=0.1)

        assert data["total_calories"] == pytest.approx(FOOD_A_NUTRITION.calories, rel=1e-2)
        assert data["total_protein_g"] == pytest.approx(FOOD_A_NUTRITION.protein_g, rel=1e-2)
        assert data["total_carbs_g"] == pytest.approx(FOOD_A_NUTRITION.carbs_g, abs=0.1)
        assert data["total_fats_g"] == pytest.approx(FOOD_A_NUTRITION.fats_g, rel=1e-2)


# ---------------------------------------------------------------------------
# 2. test_daily_total_aggregation
# ---------------------------------------------------------------------------

class TestDailyTotalAggregation:
    """Log two meals on the same day, GET /api/nutrition/daily returns combined macros."""

    def _log_meal(self, db, food_name: str, quantity_g: float, nutrition: NutritionResult):
        """Log a single-item meal via the API, returning the response JSON."""
        with patch(
            "app.api.nutrition.resolve_food",
            new=AsyncMock(return_value=nutrition),
        ):
            return client.post(
                "/api/meals",
                json={
                    "meal_type": "breakfast",
                    "logged_at": datetime.now(timezone.utc).isoformat(),
                    "items": [{"food_name": food_name, "quantity_g": quantity_g}],
                },
            )

    def test_daily_total_aggregation(self, db):
        _seed_food_item(db, FOOD_A_NUTRITION)
        _seed_food_item(db, FOOD_B_NUTRITION)
        db.flush()

        today_str = date.today().isoformat()

        _override_auth_and_db(db)
        try:
            r1 = self._log_meal(db, "Chicken Breast", 150.0, FOOD_A_NUTRITION)
            assert r1.status_code == 201, r1.text

            r2 = self._log_meal(db, "Brown Rice", 200.0, FOOD_B_NUTRITION)
            assert r2.status_code == 201, r2.text

            r = client.get("/api/nutrition/daily", params={"date": today_str})
        finally:
            _clear_overrides()

        assert r.status_code == 200
        data = r.json()

        expected_calories = FOOD_A_NUTRITION.calories + FOOD_B_NUTRITION.calories
        expected_protein = FOOD_A_NUTRITION.protein_g + FOOD_B_NUTRITION.protein_g
        expected_carbs = FOOD_A_NUTRITION.carbs_g + FOOD_B_NUTRITION.carbs_g
        expected_fats = FOOD_A_NUTRITION.fats_g + FOOD_B_NUTRITION.fats_g

        assert data["calories_consumed"] == pytest.approx(expected_calories, rel=1e-2)
        assert data["protein_g"] == pytest.approx(expected_protein, rel=1e-2)
        assert data["carbs_g"] == pytest.approx(expected_carbs, rel=1e-2)
        assert data["fats_g"] == pytest.approx(expected_fats, rel=1e-2)


# ---------------------------------------------------------------------------
# 3. test_delete_meal_reduces_daily_total
# ---------------------------------------------------------------------------

class TestDeleteMealReducesDailyTotal:
    """Log two meals, delete one, assert GET /api/nutrition/daily reflects only the survivor."""

    def test_delete_meal_reduces_daily_total(self, db):
        _seed_food_item(db, FOOD_A_NUTRITION)
        _seed_food_item(db, FOOD_B_NUTRITION)
        db.flush()

        today_str = date.today().isoformat()

        _override_auth_and_db(db)
        try:
            # Log meal 1 (Chicken Breast)
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_A_NUTRITION),
            ):
                r1 = client.post(
                    "/api/meals",
                    json={
                        "meal_type": "lunch",
                        "logged_at": datetime.now(timezone.utc).isoformat(),
                        "items": [{"food_name": "Chicken Breast", "quantity_g": 150.0}],
                    },
                )
            assert r1.status_code == 201, r1.text
            meal1_id = r1.json()["id"]

            # Log meal 2 (Brown Rice)
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_B_NUTRITION),
            ):
                r2 = client.post(
                    "/api/meals",
                    json={
                        "meal_type": "dinner",
                        "logged_at": datetime.now(timezone.utc).isoformat(),
                        "items": [{"food_name": "Brown Rice", "quantity_g": 200.0}],
                    },
                )
            assert r2.status_code == 201, r2.text

            # Delete meal 1
            del_r = client.delete(f"/api/meals/{meal1_id}")
            assert del_r.status_code == 204

            # Daily totals should now only include meal 2
            daily_r = client.get("/api/nutrition/daily", params={"date": today_str})
        finally:
            _clear_overrides()

        assert daily_r.status_code == 200
        data = daily_r.json()

        assert data["calories_consumed"] == pytest.approx(FOOD_B_NUTRITION.calories, rel=1e-2)
        assert data["protein_g"] == pytest.approx(FOOD_B_NUTRITION.protein_g, rel=1e-2)
        assert data["carbs_g"] == pytest.approx(FOOD_B_NUTRITION.carbs_g, rel=1e-2)
        assert data["fats_g"] == pytest.approx(FOOD_B_NUTRITION.fats_g, rel=1e-2)


# ---------------------------------------------------------------------------
# 4. test_get_meals_by_date_filters_correctly
# ---------------------------------------------------------------------------

class TestGetMealsByDateFilters:
    """Log a meal for today and one for yesterday; date filter returns only the right one."""

    def test_get_meals_by_date_filters_correctly(self, db):
        """GET /api/meals?date=<today> returns today's meal but not yesterday's."""
        # Seed both food items so the post-resolver DB lookup in log_meal succeeds
        _seed_food_item(db, FOOD_A_NUTRITION)
        _seed_food_item(db, FOOD_B_NUTRITION)
        db.flush()

        now_utc = datetime.now(timezone.utc)
        today = now_utc.date()
        yesterday = today - timedelta(days=1)

        today_logged_at = now_utc.isoformat()
        yesterday_logged_at = (now_utc - timedelta(days=1)).isoformat()

        _override_auth_and_db(db)
        try:
            # Log today's meal
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_A_NUTRITION),
            ):
                r_today = client.post(
                    "/api/meals",
                    json={
                        "meal_type": "breakfast",
                        "logged_at": today_logged_at,
                        "items": [{"food_name": "Chicken Breast", "quantity_g": 150.0}],
                    },
                )
            assert r_today.status_code == 201, r_today.text
            today_meal_id = r_today.json()["id"]

            # Log yesterday's meal
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_B_NUTRITION),
            ):
                r_yesterday = client.post(
                    "/api/meals",
                    json={
                        "meal_type": "dinner",
                        "logged_at": yesterday_logged_at,
                        "items": [{"food_name": "Brown Rice", "quantity_g": 200.0}],
                    },
                )
            assert r_yesterday.status_code == 201, r_yesterday.text
            yesterday_meal_id = r_yesterday.json()["id"]

            # Fetch today's meals only
            r = client.get("/api/meals", params={"date": today.isoformat()})
        finally:
            _clear_overrides()

        assert r.status_code == 200
        ids = [m["id"] for m in r.json()]
        assert today_meal_id in ids
        assert yesterday_meal_id not in ids

    def test_get_meals_by_date_excludes_other_days(self, db):
        """GET /api/meals?date=<yesterday> returns only yesterday's meal."""
        _seed_food_item(db, FOOD_A_NUTRITION)
        _seed_food_item(db, FOOD_B_NUTRITION)
        db.flush()

        now_utc = datetime.now(timezone.utc)
        today = now_utc.date()
        yesterday = today - timedelta(days=1)

        _override_auth_and_db(db)
        try:
            # Log today
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_A_NUTRITION),
            ):
                client.post(
                    "/api/meals",
                    json={
                        "meal_type": "lunch",
                        "logged_at": now_utc.isoformat(),
                        "items": [{"food_name": "Chicken Breast", "quantity_g": 150.0}],
                    },
                )

            # Log yesterday
            with patch(
                "app.api.nutrition.resolve_food",
                new=AsyncMock(return_value=FOOD_B_NUTRITION),
            ):
                r_yest = client.post(
                    "/api/meals",
                    json={
                        "meal_type": "dinner",
                        "logged_at": (now_utc - timedelta(days=1)).isoformat(),
                        "items": [{"food_name": "Brown Rice", "quantity_g": 200.0}],
                    },
                )
            assert r_yest.status_code == 201
            yest_id = r_yest.json()["id"]

            r = client.get("/api/meals", params={"date": yesterday.isoformat()})
        finally:
            _clear_overrides()

        assert r.status_code == 200
        ids = [m["id"] for m in r.json()]
        assert yest_id in ids
        assert len(ids) == 1
