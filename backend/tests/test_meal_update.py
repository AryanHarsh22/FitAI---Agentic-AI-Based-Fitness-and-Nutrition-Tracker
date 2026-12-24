"""Task 6.4 — PATCH /api/meals/{meal_id} tests."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.nutrition import FoodItem, FoodSource, Meal, MealItem, MealType

client = TestClient(app, raise_server_exceptions=False)

TEST_UID = "meal_update_test_uid"
OTHER_UID = "other_user_uid"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def auth_headers():
    return {"Authorization": "Bearer mock.token"}


def mock_auth(uid: str = TEST_UID):
    return patch(
        "app.core.firebase.auth.verify_id_token",
        return_value={"uid": uid, "email": f"{uid}@test.com"},
    )


def mock_firebase():
    return patch("app.core.firebase._get_firebase_app", return_value=MagicMock())


def _seed_food(db, name="Chicken Breast") -> FoodItem:
    fi = FoodItem(
        name=name,
        source=FoodSource.custom,
        calories_per_100g=Decimal("200"),
        protein_per_100g=Decimal("30"),
        carbs_per_100g=Decimal("10"),
        fats_per_100g=Decimal("5"),
        fibre_per_100g=Decimal("2"),
    )
    db.add(fi)
    db.flush()
    return fi


def _seed_meal(db, user_id: str) -> Meal:
    m = Meal(
        user_id=user_id,
        meal_type=MealType.lunch,
        logged_at=datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
    )
    db.add(m)
    db.flush()
    return m


def _seed_meal_item(db, meal: Meal, food: FoodItem, grams: float = 100.0) -> MealItem:
    qty = Decimal(str(grams))
    factor = qty / Decimal("100")
    mi = MealItem(
        meal_id=meal.id,
        food_item_id=food.id,
        food_name=food.name,
        quantity_grams=qty,
        calories=(food.calories_per_100g * factor).quantize(Decimal("0.01")),
        protein=(food.protein_per_100g * factor).quantize(Decimal("0.01")),
        carbs=(food.carbs_per_100g * factor).quantize(Decimal("0.01")),
        fats=(food.fats_per_100g * factor).quantize(Decimal("0.01")),
        fibre=(food.fibre_per_100g * factor).quantize(Decimal("0.01")),
    )
    db.add(mi)
    db.flush()
    return mi


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPatchMealItem:
    def test_requires_auth(self):
        r = client.patch(f"/api/meals/{uuid.uuid4()}", json={"item_id": str(uuid.uuid4()), "quantity_g": 150})
        assert r.status_code == 401

    def test_returns_404_for_nonexistent_meal(self):
        with mock_firebase(), mock_auth():
            r = client.patch(
                f"/api/meals/{uuid.uuid4()}",
                json={"item_id": str(uuid.uuid4()), "quantity_g": 150},
                headers=auth_headers(),
            )
        assert r.status_code == 404

    def test_returns_404_for_other_users_meal(self, db):
        food = _seed_food(db, "Other User Food")
        meal = _seed_meal(db, OTHER_UID)
        mi = _seed_meal_item(db, meal, food, 100.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/meals/{meal.id}",
                json={"item_id": str(mi.id), "quantity_g": 200},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_returns_404_for_nonexistent_item(self, db):
        meal = _seed_meal(db, TEST_UID)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/meals/{meal.id}",
                json={"item_id": str(uuid.uuid4()), "quantity_g": 200},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_updates_quantity_and_recalculates_nutrition(self, db):
        """200 g of a 200 kcal/100g food should give 400 kcal after update."""
        food = _seed_food(db, "Rice")
        meal = _seed_meal(db, TEST_UID)
        mi = _seed_meal_item(db, meal, food, grams=100.0)  # start at 100 g
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/meals/{meal.id}",
                json={"item_id": str(mi.id), "quantity_g": 200.0},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        item = next(i for i in data["items"] if i["id"] == str(mi.id))
        assert item["quantity_g"] == pytest.approx(200.0)
        assert item["calories"] == pytest.approx(400.0)   # 200 * 200/100
        assert item["protein_g"] == pytest.approx(60.0)   # 30 * 200/100
        assert item["carbs_g"] == pytest.approx(20.0)     # 10 * 200/100
        assert item["fats_g"] == pytest.approx(10.0)      # 5 * 200/100
        assert item["fibre_g"] == pytest.approx(4.0)      # 2 * 200/100

    def test_updated_totals_reflected_in_response(self, db):
        """total_calories on the MealResponse should sum all items after update."""
        food = _seed_food(db, "Oats")
        meal = _seed_meal(db, TEST_UID)
        mi1 = _seed_meal_item(db, meal, food, grams=100.0)   # 200 kcal
        _seed_meal_item(db, meal, food, grams=50.0)           # 100 kcal
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            # Update mi1 from 100 g to 200 g → 400 kcal; other stays 100 kcal → total 500
            r = client.patch(
                f"/api/meals/{meal.id}",
                json={"item_id": str(mi1.id), "quantity_g": 200.0},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json()["total_calories"] == pytest.approx(500.0)

    def test_does_not_update_deleted_meal(self, db):
        food = _seed_food(db, "Deleted Food")
        meal = _seed_meal(db, TEST_UID)
        mi = _seed_meal_item(db, meal, food, 100.0)
        meal.deleted_at = datetime.now(timezone.utc)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/meals/{meal.id}",
                json={"item_id": str(mi.id), "quantity_g": 200},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_item_from_different_meal_returns_404(self, db):
        """An item_id that exists but belongs to a different meal must 404."""
        food = _seed_food(db, "Cross Meal Food")
        meal_a = _seed_meal(db, TEST_UID)
        meal_b = _seed_meal(db, TEST_UID)
        mi_b = _seed_meal_item(db, meal_b, food, 100.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            from app.db.session import get_db
            app.dependency_overrides[get_db] = lambda: db
            # Request targets meal_a but provides mi_b's id
            r = client.patch(
                f"/api/meals/{meal_a.id}",
                json={"item_id": str(mi_b.id), "quantity_g": 150},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 404
