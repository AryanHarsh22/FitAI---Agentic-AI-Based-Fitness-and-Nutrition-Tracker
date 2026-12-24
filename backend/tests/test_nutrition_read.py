"""Task 6.2 — GET /api/meals?date= and GET /api/meals/{meal_id} tests."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.nutrition import FoodItem, FoodSource, Meal, MealItem, MealType

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

TEST_UID = "nutrition_read_test_uid"
OTHER_UID = "other_user_uid"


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
# DB fixtures — create real rows via the test DB (conftest transactional session)
# ---------------------------------------------------------------------------

def _seed_food(db, name="Chicken Breast") -> FoodItem:
    fi = FoodItem(
        name=name,
        source=FoodSource.custom,
        calories_per_100g=Decimal("165"),
        protein_per_100g=Decimal("31"),
        carbs_per_100g=Decimal("0"),
        fats_per_100g=Decimal("3.6"),
        fibre_per_100g=Decimal("0"),
    )
    db.add(fi)
    db.flush()
    return fi


def _seed_meal(db, user_id: str, logged_at: datetime, meal_type=MealType.lunch) -> Meal:
    m = Meal(user_id=user_id, meal_type=meal_type, logged_at=logged_at)
    db.add(m)
    db.flush()
    return m


def _seed_meal_item(db, meal: Meal, food: FoodItem, grams: float = 200.0) -> MealItem:
    mi = MealItem(
        meal_id=meal.id,
        food_item_id=food.id,
        food_name=food.name,
        quantity_grams=Decimal(str(grams)),
        calories=Decimal(str(food.calories_per_100g * Decimal(str(grams)) / 100)),
        protein=Decimal(str(food.protein_per_100g * Decimal(str(grams)) / 100)),
        carbs=Decimal(str(food.carbs_per_100g * Decimal(str(grams)) / 100)),
        fats=Decimal(str(food.fats_per_100g * Decimal(str(grams)) / 100)),
        fibre=Decimal(str(food.fibre_per_100g * Decimal(str(grams)) / 100)),
    )
    db.add(mi)
    db.flush()
    return mi


# ---------------------------------------------------------------------------
# GET /api/meals?date= tests
# ---------------------------------------------------------------------------

class TestListMealsByDate:
    def test_requires_auth(self):
        r = client.get("/api/meals", params={"date": "2024-01-15"})
        assert r.status_code == 401

    def test_requires_date_param(self):
        with mock_firebase(), mock_auth():
            r = client.get("/api/meals", headers=auth_headers())
        assert r.status_code == 422

    def test_returns_empty_list_when_no_meals(self):
        with mock_firebase(), mock_auth():
            r = client.get("/api/meals", params={"date": "2000-01-01"}, headers=auth_headers())
        assert r.status_code == 200
        assert r.json() == []

    def test_returns_meals_for_date(self, db):
        """Meals logged on the target date are returned; meal on a different date is not."""
        food = _seed_food(db)
        target_dt = datetime(2024, 3, 10, 12, 0, 0, tzinfo=timezone.utc)
        other_dt = datetime(2024, 3, 11, 8, 0, 0, tzinfo=timezone.utc)

        meal_on_date = _seed_meal(db, TEST_UID, target_dt)
        _seed_meal_item(db, meal_on_date, food)

        meal_other_day = _seed_meal(db, TEST_UID, other_dt)
        _seed_meal_item(db, meal_other_day, food)

        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            # Override the app's DB dependency to use our test session
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/meals", params={"date": "2024-03-10"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert str(meal_on_date.id) == data[0]["id"]

    def test_does_not_return_deleted_meals(self, db):
        food = _seed_food(db, name="Deleted Food")
        logged_at = datetime(2024, 5, 1, 9, 0, 0, tzinfo=timezone.utc)
        meal = _seed_meal(db, TEST_UID, logged_at)
        _seed_meal_item(db, meal, food)
        # Soft-delete the meal
        meal.deleted_at = datetime.now(timezone.utc)
        db.flush()
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/meals", params={"date": "2024-05-01"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_does_not_return_other_users_meals(self, db):
        food = _seed_food(db, name="Other User Food")
        logged_at = datetime(2024, 6, 15, 10, 0, 0, tzinfo=timezone.utc)
        other_meal = _seed_meal(db, OTHER_UID, logged_at)
        _seed_meal_item(db, other_meal, food)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/meals", params={"date": "2024-06-15"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_includes_computed_totals(self, db):
        food = _seed_food(db, name="Rice")  # 165 kcal/100g
        logged_at = datetime(2024, 7, 4, 13, 0, 0, tzinfo=timezone.utc)
        meal = _seed_meal(db, TEST_UID, logged_at)
        _seed_meal_item(db, meal, food, grams=200.0)  # 200g → 330 kcal
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/meals", params={"date": "2024-07-04"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["total_calories"] == pytest.approx(330.0, rel=1e-2)
        assert len(data[0]["items"]) == 1

    def test_boundary_midnight_excluded(self, db):
        """A meal logged exactly at midnight of day+1 must NOT appear for day."""
        food = _seed_food(db, name="Midnight Snack")
        # Exactly midnight of 2024-08-02 UTC = start of day 2024-08-02, not 2024-08-01
        boundary_dt = datetime(2024, 8, 2, 0, 0, 0, tzinfo=timezone.utc)
        meal = _seed_meal(db, TEST_UID, boundary_dt)
        _seed_meal_item(db, meal, food)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/meals", params={"date": "2024-08-01"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_boundary_last_second_included(self, db):
        """A meal at 23:59:59 on the target date must appear."""
        food = _seed_food(db, name="Late Dinner")
        last_second_dt = datetime(2024, 8, 1, 23, 59, 59, tzinfo=timezone.utc)
        meal = _seed_meal(db, TEST_UID, last_second_dt)
        _seed_meal_item(db, meal, food)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/meals", params={"date": "2024-08-01"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert len(r.json()) == 1


# ---------------------------------------------------------------------------
# GET /api/meals/{meal_id} tests
# ---------------------------------------------------------------------------

class TestGetMealById:
    def test_requires_auth(self):
        r = client.get(f"/api/meals/{uuid.uuid4()}")
        assert r.status_code == 401

    def test_returns_404_for_nonexistent_meal(self):
        with mock_firebase(), mock_auth():
            r = client.get(f"/api/meals/{uuid.uuid4()}", headers=auth_headers())
        assert r.status_code == 404

    def test_returns_meal_with_items(self, db):
        food = _seed_food(db, name="Paneer")
        logged_at = datetime(2024, 9, 1, 12, 0, 0, tzinfo=timezone.utc)
        meal = _seed_meal(db, TEST_UID, logged_at, meal_type=MealType.dinner)
        mi = _seed_meal_item(db, meal, food, grams=150.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/meals/{meal.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert data["id"] == str(meal.id)
        assert data["meal_type"] == "dinner"
        assert len(data["items"]) == 1
        assert data["items"][0]["food_name"] == "Paneer"
        assert data["items"][0]["quantity_g"] == pytest.approx(150.0)

    def test_returns_404_for_deleted_meal(self, db):
        food = _seed_food(db, name="Ghost Meal Food")
        logged_at = datetime(2024, 10, 1, 8, 0, 0, tzinfo=timezone.utc)
        meal = _seed_meal(db, TEST_UID, logged_at)
        _seed_meal_item(db, meal, food)
        meal.deleted_at = datetime.now(timezone.utc)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/meals/{meal.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_returns_404_for_other_users_meal(self, db):
        food = _seed_food(db, name="Other User Meal Food")
        logged_at = datetime(2024, 11, 1, 9, 0, 0, tzinfo=timezone.utc)
        meal = _seed_meal(db, OTHER_UID, logged_at)
        _seed_meal_item(db, meal, food)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/meals/{meal.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404
