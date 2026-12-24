"""Task 7.8 — Volume calculation, PR flagging, and exercise history order tests."""
from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.models.workout import Exercise, MuscleGroup

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Auth helpers (mirror test_workouts_read.py)
# ---------------------------------------------------------------------------

TEST_UID = "workout_logic_test_uid"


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


def _seed_exercise(db, name: str = "Bench Press") -> Exercise:
    ex = Exercise(name=name, muscle_group=MuscleGroup.chest, equipment="barbell")
    db.add(ex)
    db.flush()
    return ex


def _post_workout(exercise_id, sets: list[dict], workout_date: str = "2024-01-15"):
    """POST /api/workouts and return the response."""
    return client.post(
        "/api/workouts",
        json={
            "workout_date": workout_date,
            "exercises": [{"exercise_id": str(exercise_id), "sets": sets}],
        },
        headers=auth_headers(),
    )


# ---------------------------------------------------------------------------
# 1. Volume calculation
# ---------------------------------------------------------------------------


class TestVolumeCalculation:
    def test_volume_calculation(self, db):
        """4 sets × 8 reps × 70 kg = 2240 kg total volume."""
        ex = _seed_exercise(db, name="Bench Press Volume")
        db.commit()

        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db
            r = _post_workout(
                ex.id,
                sets=[{"reps": 8, "weight_kg": 70.0}] * 4,
            )
            app.dependency_overrides.clear()

        assert r.status_code == 201
        data = r.json()
        assert data["exercises"][0]["total_volume_kg"] == 2240.0
        assert data["total_volume_kg"] == 2240.0


# ---------------------------------------------------------------------------
# 2. PR flagging — new record
# ---------------------------------------------------------------------------


class TestPRFlagging:
    def test_pr_flagging_on_new_record(self, db):
        """Second log at 75 kg (after 70 kg first log) → is_pr == True."""
        ex = _seed_exercise(db, name="Bench Press PR")
        db.commit()

        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db

            # First session at 70 kg — first ever log counts as a PR
            r1 = _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 70.0}], workout_date="2024-01-01")
            assert r1.status_code == 201

            # Second session at 75 kg — should be a PR
            r2 = _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 75.0}], workout_date="2024-01-15")
            app.dependency_overrides.clear()

        assert r2.status_code == 201
        assert r2.json()["exercises"][0]["is_pr"] is True

    def test_no_pr_when_weight_not_exceeded(self, db):
        """Second log at 65 kg (after 70 kg) → is_pr == False."""
        ex = _seed_exercise(db, name="Bench Press No PR")
        db.commit()

        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db

            r1 = _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 70.0}], workout_date="2024-01-01")
            assert r1.status_code == 201

            r2 = _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 65.0}], workout_date="2024-01-15")
            app.dependency_overrides.clear()

        assert r2.status_code == 201
        assert r2.json()["exercises"][0]["is_pr"] is False


# ---------------------------------------------------------------------------
# 3. Exercise history chronological order
# ---------------------------------------------------------------------------


class TestExerciseHistoryOrder:
    def test_exercise_history_chronological_order(self, db):
        """GET /api/exercises/{id}/history returns logs sorted oldest workout_date first."""
        ex = _seed_exercise(db, name="Deadlift History Order")
        db.commit()

        with mock_firebase(), mock_auth():
            app.dependency_overrides[get_db] = lambda: db

            # Log three sessions on out-of-order dates
            _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 100.0}], workout_date="2024-03-10")
            _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 110.0}], workout_date="2024-01-05")
            _post_workout(ex.id, sets=[{"reps": 5, "weight_kg": 105.0}], workout_date="2024-02-20")

            r = client.get(f"/api/exercises/{ex.id}/history", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        history = r.json()
        assert len(history) == 3

        # Extract the max weight from each log's sets to identify the sessions
        weights = [log["sets"][0]["weight_kg"] for log in history]
        # Oldest date (2024-01-05, 110 kg) first, then 2024-02-20 (105 kg), then 2024-03-10 (100 kg)
        assert weights == [110.0, 105.0, 100.0]
