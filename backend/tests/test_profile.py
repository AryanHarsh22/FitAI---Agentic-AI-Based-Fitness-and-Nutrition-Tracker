"""Task 4 — profile service unit tests and API integration tests."""
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.services.profile import (
    calculate_bmr,
    calculate_tdee,
    calculate_nutrition_targets,
    estimate_lean_body_mass,
)
from app.models.user import Sex, ActivityLevel, FitnessGoalType

client = TestClient(app, raise_server_exceptions=False)

# ── Reusable mock token ───────────────────────────────────────────────────────

MOCK_TOKEN = {"uid": "profile_test_uid", "email": "profile@test.com"}

def auth_headers():
    return {"Authorization": "Bearer mock.token"}

def mock_auth(uid: str = "profile_test_uid"):
    token = {"uid": uid, "email": f"{uid}@test.com"}
    return patch("app.core.firebase.auth.verify_id_token", return_value=token)

def mock_firebase():
    return patch("app.core.firebase._get_firebase_app", return_value=MagicMock())


# ── Service unit tests ────────────────────────────────────────────────────────

class TestCalculateBMR:
    def test_male(self):
        # 25yo male, 80kg, 175cm → 10*80 + 6.25*175 - 5*25 + 5 = 1773.75
        result = calculate_bmr(Sex.male, 80, 175, 25)
        assert result == pytest.approx(1773.75, rel=1e-3)

    def test_female(self):
        # 30yo female, 60kg, 165cm → 10*60 + 6.25*165 - 5*30 - 161 = 1320.25
        result = calculate_bmr(Sex.female, 60, 165, 30)
        assert result == pytest.approx(1320.25, rel=1e-3)

    def test_other_sex_uses_female_formula(self):
        result_other  = calculate_bmr(Sex.other, 70, 170, 28)
        result_female = calculate_bmr(Sex.female, 70, 170, 28)
        assert result_other == result_female


class TestCalculateTDEE:
    def test_sedentary_multiplier(self):
        tdee = calculate_tdee(1800, ActivityLevel.sedentary)
        assert tdee == pytest.approx(1800 * 1.2, rel=1e-3)

    def test_very_active_multiplier(self):
        tdee = calculate_tdee(1800, ActivityLevel.very_active)
        assert tdee == pytest.approx(1800 * 1.725, rel=1e-3)


class TestNutritionTargets:
    def _targets(self, goal=FitnessGoalType.general_fitness, sex=Sex.male,
                 weight=80, height=175, age=25, activity=ActivityLevel.moderately_active):
        return calculate_nutrition_targets(sex, weight, height, age, activity, goal)

    def test_fat_loss_reduces_calories(self):
        maintenance = self._targets(FitnessGoalType.general_fitness)
        fat_loss    = self._targets(FitnessGoalType.fat_loss)
        assert fat_loss["daily_calorie_target"] == pytest.approx(
            maintenance["daily_calorie_target"] - 500, rel=1e-3
        )

    def test_muscle_building_adds_calories(self):
        maintenance    = self._targets(FitnessGoalType.general_fitness)
        muscle_building = self._targets(FitnessGoalType.muscle_building)
        assert muscle_building["daily_calorie_target"] == pytest.approx(
            maintenance["daily_calorie_target"] + 300, rel=1e-3
        )

    def test_protein_based_on_lbm(self):
        targets = self._targets()
        lbm = estimate_lean_body_mass(Sex.male, 80, 175)
        assert targets["protein_target_g"] == pytest.approx(2.0 * lbm, rel=1e-2)

    def test_fats_are_25_pct_of_calories(self):
        targets = self._targets()
        expected_fats = round((targets["daily_calorie_target"] * 0.25) / 9, 1)
        assert targets["fats_target_g"] == pytest.approx(expected_fats, rel=1e-2)

    def test_calories_balance(self):
        """protein*4 + carbs*4 + fats*9 should roughly equal calorie target (±5 kcal rounding)."""
        targets = self._targets()
        kcal_from_macros = (
            targets["protein_target_g"] * 4
            + targets["carbs_target_g"] * 4
            + targets["fats_target_g"] * 9
        )
        assert kcal_from_macros == pytest.approx(targets["daily_calorie_target"], abs=5)

    def test_carbs_never_negative(self):
        # Very high protein/fat scenario shouldn't produce negative carbs
        targets = calculate_nutrition_targets(
            Sex.male, weight_kg=120, height_cm=180, age=30,
            activity_level=ActivityLevel.sedentary,
            goal_type=FitnessGoalType.fat_loss,
        )
        assert targets["carbs_target_g"] >= 0

    def test_invalid_activity_level_raises(self):
        with pytest.raises((KeyError, ValueError)):
            calculate_nutrition_targets(Sex.male, 80, 175, 25, "invalid", FitnessGoalType.fat_loss)


# ── API integration tests ─────────────────────────────────────────────────────

VALID_PROFILE_BODY = {
    "age": 25,
    "height_cm": 175,
    "weight_kg": 80,
    "sex": "male",
    "activity_level": "moderately_active",
    "goal_type": "fat_loss",
    "target_weight_kg": 72,
    "dietary_preferences": ["non-vegetarian"],
    "workout_days_per_week": 4,
}


def test_create_profile_returns_201():
    import time
    uid = f"create_profile_uid_{int(time.time())}"
    with mock_firebase(), mock_auth(uid):
        r = client.post("/api/profile", json=VALID_PROFILE_BODY, headers=auth_headers())
    assert r.status_code == 201
    data = r.json()
    assert data["profile"]["age"] == 25
    assert data["profile"]["sex"] == "male"
    assert data["nutrition_targets"]["daily_calorie_target"] > 0
    assert data["nutrition_targets"]["protein_target_g"] > 0
    assert data["goal"]["goal_type"] == "fat_loss"


def test_create_profile_duplicate_returns_409():
    import time
    uid = f"duplicate_profile_uid_{int(time.time())}"
    with mock_firebase(), mock_auth(uid):
        client.post("/api/profile", json=VALID_PROFILE_BODY, headers=auth_headers())
        r = client.post("/api/profile", json=VALID_PROFILE_BODY, headers=auth_headers())
    assert r.status_code == 409


def test_get_profile_returns_saved_data():
    import time
    uid = f"get_profile_uid_{int(time.time())}"
    with mock_firebase(), mock_auth(uid):
        client.post("/api/profile", json=VALID_PROFILE_BODY, headers=auth_headers())
        r = client.get("/api/profile", headers=auth_headers())
    assert r.status_code == 200
    assert r.json()["profile"]["height_cm"] == 175


def test_get_profile_404_before_creation():
    # Use a different UID that has no profile
    no_profile_token = {"uid": "no_profile_uid_xyz", "email": "noprofile@test.com"}
    with mock_firebase():
        with patch("app.core.firebase.auth.verify_id_token", return_value=no_profile_token):
            r = client.get("/api/profile", headers=auth_headers())
    assert r.status_code == 404


def test_patch_profile_recalculates_targets():
    import time
    uid = f"patch_test_uid_{int(time.time())}"
    patch_token = {"uid": uid, "email": f"{uid}@test.com"}
    with mock_firebase():
        with patch("app.core.firebase.auth.verify_id_token", return_value=patch_token):
            create_r = client.post("/api/profile", json=VALID_PROFILE_BODY, headers=auth_headers())
            assert create_r.status_code == 201, create_r.text
            original_calories = create_r.json()["nutrition_targets"]["daily_calorie_target"]

            # Switch from fat_loss to muscle_building — calories should increase by 800
            patch_r = client.patch(
                "/api/profile",
                json={"goal_type": "muscle_building"},
                headers=auth_headers(),
            )
    assert patch_r.status_code == 200
    new_calories = patch_r.json()["nutrition_targets"]["daily_calorie_target"]
    # fat_loss = -500, muscle_building = +300 → diff should be +800
    assert new_calories == pytest.approx(original_calories + 800, abs=1)


def test_create_profile_rejects_invalid_activity():
    bad_body = {**VALID_PROFILE_BODY, "activity_level": "super_active"}
    with mock_firebase(), mock_auth("invalid_activity_uid"):
        r = client.post("/api/profile", json=bad_body, headers=auth_headers())
    assert r.status_code == 422


def test_create_profile_requires_auth():
    r = client.post("/api/profile", json=VALID_PROFILE_BODY)
    assert r.status_code == 401
