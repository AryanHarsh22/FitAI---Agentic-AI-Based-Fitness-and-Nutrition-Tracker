"""Task 6.6 — GET /api/nutrition/weekly tests."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.models.nutrition import FoodItem, FoodSource, Meal, MealItem, MealType
from app.models.user import NutritionTarget

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

TEST_UID = "weekly_test_uid"


def auth_headers():
    return {"Authorization": "Bearer mock.token"}


def mock_auth(uid: str = TEST_UID):
    return patch(
        "app.core.firebase.auth.verify_id_token",
        return_value={"uid": uid, "email": f"{uid}@test.com"},
    )


def mock_firebase():
    return patch("app.core.firebase._get_firebase_app", return_value=MagicMock())


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------

def _seed_food(db, name: str = "Chicken Breast") -> FoodItem:
    fi = FoodItem(
        name=name,
        source=FoodSource.custom,
        calories_per_100g=Decimal("200"),
        protein_per_100g=Decimal("30"),
        carbs_per_100g=Decimal("0"),
        fats_per_100g=Decimal("5"),
        fibre_per_100g=Decimal("0"),
    )
    db.add(fi)
    db.flush()
    return fi


def _seed_meal_with_item(db, uid: str, logged_at: datetime, food: FoodItem, grams: float = 100.0) -> Meal:
    meal = Meal(user_id=uid, meal_type=MealType.lunch, logged_at=logged_at)
    db.add(meal)
    db.flush()
    factor = Decimal(str(grams)) / Decimal("100")
    mi = MealItem(
        meal_id=meal.id,
        food_item_id=food.id,
        food_name=food.name,
        quantity_grams=Decimal(str(grams)),
        calories=(food.calories_per_100g * factor).quantize(Decimal("0.01")),
        protein=(food.protein_per_100g * factor).quantize(Decimal("0.01")),
        carbs=(food.carbs_per_100g * factor).quantize(Decimal("0.01")),
        fats=(food.fats_per_100g * factor).quantize(Decimal("0.01")),
        fibre=(food.fibre_per_100g * factor).quantize(Decimal("0.01")),
    )
    db.add(mi)
    db.flush()
    return meal


def _seed_target(db, uid: str, calories: float = 2000.0) -> NutritionTarget:
    t = NutritionTarget(
        user_id=uid,
        daily_calorie_target=Decimal(str(calories)),
        protein_target_g=Decimal("150"),
        carbs_target_g=Decimal("200"),
        fats_target_g=Decimal("60"),
    )
    db.add(t)
    db.flush()
    return t


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestGetWeeklyNutrition:
    def test_requires_auth(self):
        r = client.get("/api/nutrition/weekly")
        assert r.status_code == 401

    def test_returns_seven_days(self, db):
        """Response always contains exactly 7 day entries."""
        db.commit()
        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert len(data["days"]) == 7

    def test_days_sorted_oldest_first(self, db):
        """Days in the response are ordered from oldest (index 0) to today (index 6)."""
        db.commit()
        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        days = r.json()["days"]
        dates = [d["date"] for d in days]
        assert dates == sorted(dates), "Days should be sorted oldest-first"

    def test_today_is_last_day(self, db):
        """The last entry's date must equal today (UTC)."""
        db.commit()
        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        days = r.json()["days"]
        today = datetime.now(timezone.utc).date().isoformat()
        assert days[-1]["date"] == today

    def test_first_day_is_six_days_ago(self, db):
        """The first entry's date must be today minus 6 days."""
        db.commit()
        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        days = r.json()["days"]
        expected_start = (datetime.now(timezone.utc).date() - timedelta(days=6)).isoformat()
        assert days[0]["date"] == expected_start

    def test_days_without_meals_have_zero_consumed(self, db):
        """Days where the user logged nothing show 0 for all consumed fields."""
        db.commit()
        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        for day in r.json()["days"]:
            assert day["calories_consumed"] == 0.0
            assert day["protein_g"] == 0.0
            assert day["carbs_g"] == 0.0
            assert day["fats_g"] == 0.0
            assert day["fibre_g"] == 0.0

    def test_aggregates_meals_on_a_day(self, db):
        """Meals logged on a day within the window are aggregated correctly."""
        food = _seed_food(db, name="Weekly Test Food")
        # Log a meal 3 days ago (safely within the 7-day window)
        three_days_ago = datetime.now(timezone.utc).replace(
            hour=12, minute=0, second=0, microsecond=0
        ) - timedelta(days=3)
        _seed_meal_with_item(db, TEST_UID, three_days_ago, food, grams=100.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        days = r.json()["days"]
        target_date = three_days_ago.date().isoformat()
        matching = [d for d in days if d["date"] == target_date]
        assert len(matching) == 1
        # 100g at 200 kcal/100g = 200 kcal
        assert matching[0]["calories_consumed"] == pytest.approx(200.0, rel=1e-2)
        assert matching[0]["protein_g"] == pytest.approx(30.0, rel=1e-2)

    def test_excludes_meals_outside_window(self, db):
        """A meal 8 days ago must not appear in any day's totals."""
        food = _seed_food(db, name="Old Meal Food")
        eight_days_ago = datetime.now(timezone.utc).replace(
            hour=12, minute=0, second=0, microsecond=0
        ) - timedelta(days=8)
        _seed_meal_with_item(db, TEST_UID, eight_days_ago, food, grams=100.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        total_calories = sum(d["calories_consumed"] for d in r.json()["days"])
        assert total_calories == 0.0

    def test_excludes_deleted_meals(self, db):
        """Soft-deleted meals are excluded from weekly totals."""
        food = _seed_food(db, name="Deleted Meal Food")
        two_days_ago = datetime.now(timezone.utc).replace(
            hour=12, minute=0, second=0, microsecond=0
        ) - timedelta(days=2)
        meal = _seed_meal_with_item(db, TEST_UID, two_days_ago, food, grams=100.0)
        meal.deleted_at = datetime.now(timezone.utc)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        total_calories = sum(d["calories_consumed"] for d in r.json()["days"])
        assert total_calories == 0.0

    def test_uses_user_targets_when_present(self, db):
        """When a NutritionTarget exists, every day's target fields reflect it."""
        _seed_target(db, TEST_UID, calories=2500.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        for day in r.json()["days"]:
            assert day["calorie_target"] == pytest.approx(2500.0)
            assert day["protein_target_g"] == pytest.approx(150.0)

    def test_zero_targets_when_no_nutrition_target(self, db):
        """Days show 0 targets when the user has no NutritionTarget row."""
        db.commit()
        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        for day in r.json()["days"]:
            assert day["calorie_target"] == 0.0

    def test_calories_remaining_computed_correctly(self, db):
        """calories_remaining == calorie_target - calories_consumed for each day."""
        _seed_target(db, TEST_UID, calories=2000.0)
        food = _seed_food(db, name="Remaining Test Food")
        yesterday = datetime.now(timezone.utc).replace(
            hour=12, minute=0, second=0, microsecond=0
        ) - timedelta(days=1)
        _seed_meal_with_item(db, TEST_UID, yesterday, food, grams=100.0)  # 200 kcal
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/nutrition/weekly", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        days = r.json()["days"]
        yesterday_str = yesterday.date().isoformat()
        matching = [d for d in days if d["date"] == yesterday_str]
        assert len(matching) == 1
        assert matching[0]["calories_remaining"] == pytest.approx(2000.0 - 200.0, rel=1e-2)
