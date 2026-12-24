"""Tasks 7.3–7.6 — Workout CRUD endpoint tests."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.models.workout import Exercise, ExerciseLog, MuscleGroup, WorkoutSession

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

TEST_UID = "workout_read_test_uid"
OTHER_UID = "other_workout_uid"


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


def _seed_exercise(db, name="Bench Press") -> Exercise:
    ex = Exercise(name=name, muscle_group=MuscleGroup.chest, equipment="barbell")
    db.add(ex)
    db.flush()
    return ex


def _seed_session(
    db,
    user_id: str = TEST_UID,
    workout_date: date = date(2024, 1, 15),
    deleted: bool = False,
) -> WorkoutSession:
    s = WorkoutSession(
        user_id=user_id,
        workout_date=workout_date,
        muscle_groups=["chest"],
        total_volume_kg=Decimal("560"),
    )
    if deleted:
        s.deleted_at = datetime.now(timezone.utc)
    db.add(s)
    db.flush()
    return s


def _seed_log(db, session: WorkoutSession, exercise: Exercise) -> ExerciseLog:
    sets_data = [
        {"set_number": 1, "reps": 8, "weight_kg": 70.0},
        {"set_number": 2, "reps": 8, "weight_kg": 70.0},
    ]
    log = ExerciseLog(
        session_id=session.id,
        exercise_id=exercise.id,
        exercise_name=exercise.name,
        sets=sets_data,
        total_volume_kg=Decimal("1120"),
        is_pr=False,
    )
    db.add(log)
    db.flush()
    return log


# ---------------------------------------------------------------------------
# GET /api/workouts
# ---------------------------------------------------------------------------


class TestListWorkouts:
    def test_requires_auth(self):
        r = client.get("/api/workouts")
        assert r.status_code == 401

    def test_returns_empty_list_when_no_sessions(self):
        with mock_firebase(), mock_auth():
            r = client.get("/api/workouts", headers=auth_headers())
        assert r.status_code == 200
        assert r.json() == []

    def test_returns_sessions_for_current_user(self, db):
        ex = _seed_exercise(db)
        s = _seed_session(db)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/workouts", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["id"] == str(s.id)
        assert len(data[0]["exercises"]) == 1

    def test_excludes_deleted_sessions(self, db):
        ex = _seed_exercise(db, name="Deleted Session Exercise")
        s = _seed_session(db, deleted=True)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/workouts", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_excludes_other_users_sessions(self, db):
        ex = _seed_exercise(db, name="Other User Exercise")
        s = _seed_session(db, user_id=OTHER_UID)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/workouts", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_ordered_newest_first(self, db):
        ex = _seed_exercise(db, name="Order Exercise")
        s1 = _seed_session(db, workout_date=date(2024, 1, 1))
        s2 = _seed_session(db, workout_date=date(2024, 3, 1))
        s3 = _seed_session(db, workout_date=date(2024, 2, 1))
        for s in (s1, s2, s3):
            _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/workouts", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        dates = [item["workout_date"] for item in r.json()]
        assert dates == ["2024-03-01", "2024-02-01", "2024-01-01"]

    def test_start_date_filter(self, db):
        ex = _seed_exercise(db, name="Start Date Exercise")
        s_before = _seed_session(db, workout_date=date(2024, 1, 10))
        s_on = _seed_session(db, workout_date=date(2024, 1, 15))
        s_after = _seed_session(db, workout_date=date(2024, 1, 20))
        for s in (s_before, s_on, s_after):
            _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/workouts", params={"start_date": "2024-01-15"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        ids = {item["id"] for item in r.json()}
        assert str(s_on.id) in ids
        assert str(s_after.id) in ids
        assert str(s_before.id) not in ids

    def test_end_date_filter(self, db):
        ex = _seed_exercise(db, name="End Date Exercise")
        s_before = _seed_session(db, workout_date=date(2024, 1, 10))
        s_on = _seed_session(db, workout_date=date(2024, 1, 15))
        s_after = _seed_session(db, workout_date=date(2024, 1, 20))
        for s in (s_before, s_on, s_after):
            _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/workouts", params={"end_date": "2024-01-15"}, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        ids = {item["id"] for item in r.json()}
        assert str(s_before.id) in ids
        assert str(s_on.id) in ids
        assert str(s_after.id) not in ids


# ---------------------------------------------------------------------------
# GET /api/workouts/{session_id}
# ---------------------------------------------------------------------------


class TestGetWorkout:
    def test_requires_auth(self):
        r = client.get(f"/api/workouts/{uuid.uuid4()}")
        assert r.status_code == 401

    def test_returns_404_for_nonexistent(self):
        with mock_firebase(), mock_auth():
            r = client.get(f"/api/workouts/{uuid.uuid4()}", headers=auth_headers())
        assert r.status_code == 404

    def test_returns_session_with_exercise_logs(self, db):
        ex = _seed_exercise(db, name="Get Single Exercise")
        s = _seed_session(db)
        log = _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/workouts/{s.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert data["id"] == str(s.id)
        assert len(data["exercises"]) == 1
        assert data["exercises"][0]["id"] == str(log.id)
        assert data["exercises"][0]["exercise_name"] == "Get Single Exercise"
        assert len(data["exercises"][0]["sets"]) == 2

    def test_returns_404_for_deleted(self, db):
        ex = _seed_exercise(db, name="Deleted Workout Ex")
        s = _seed_session(db, deleted=True)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/workouts/{s.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_returns_404_for_other_users_session(self, db):
        ex = _seed_exercise(db, name="Other User Single Ex")
        s = _seed_session(db, user_id=OTHER_UID)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/workouts/{s.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404


# ---------------------------------------------------------------------------
# GET /api/exercises/{exercise_id}/history
# ---------------------------------------------------------------------------


class TestExerciseHistory:
    def test_requires_auth(self):
        r = client.get(f"/api/exercises/{uuid.uuid4()}/history")
        assert r.status_code == 401

    def test_returns_empty_for_no_logs(self):
        with mock_firebase(), mock_auth():
            r = client.get(f"/api/exercises/{uuid.uuid4()}/history", headers=auth_headers())
        assert r.status_code == 200
        assert r.json() == []

    def test_returns_logs_sorted_ascending(self, db):
        ex = _seed_exercise(db, name="History Exercise")
        s1 = _seed_session(db, workout_date=date(2024, 3, 1))
        s2 = _seed_session(db, workout_date=date(2024, 1, 1))
        s3 = _seed_session(db, workout_date=date(2024, 2, 1))
        log1 = _seed_log(db, s1, ex)
        log2 = _seed_log(db, s2, ex)
        log3 = _seed_log(db, s3, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/exercises/{ex.id}/history", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        returned_ids = [item["id"] for item in r.json()]
        assert returned_ids == [str(log2.id), str(log3.id), str(log1.id)]

    def test_excludes_logs_from_deleted_sessions(self, db):
        ex = _seed_exercise(db, name="Deleted Session History Ex")
        s = _seed_session(db, deleted=True)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/exercises/{ex.id}/history", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_excludes_other_users_logs(self, db):
        ex = _seed_exercise(db, name="Other User History Ex")
        s = _seed_session(db, user_id=OTHER_UID)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(f"/api/exercises/{ex.id}/history", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []


# ---------------------------------------------------------------------------
# PATCH /api/workouts/{session_id}
# ---------------------------------------------------------------------------


class TestUpdateWorkout:
    def test_requires_auth(self):
        r = client.patch(f"/api/workouts/{uuid.uuid4()}", json={"notes": "hi"})
        assert r.status_code == 401

    def test_returns_404_for_nonexistent(self):
        with mock_firebase(), mock_auth():
            r = client.patch(
                f"/api/workouts/{uuid.uuid4()}",
                json={"notes": "hi"},
                headers=auth_headers(),
            )
        assert r.status_code == 404

    def test_updates_notes(self, db):
        ex = _seed_exercise(db, name="Update Notes Ex")
        s = _seed_session(db)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/workouts/{s.id}",
                json={"notes": "great session"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json()["notes"] == "great session"

    def test_updates_workout_date(self, db):
        ex = _seed_exercise(db, name="Update Date Ex")
        s = _seed_session(db, workout_date=date(2024, 1, 15))
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/workouts/{s.id}",
                json={"workout_date": "2024-02-20"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json()["workout_date"] == "2024-02-20"

    def test_returns_404_for_deleted(self, db):
        ex = _seed_exercise(db, name="Deleted Patch Ex")
        s = _seed_session(db, deleted=True)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/workouts/{s.id}",
                json={"notes": "nope"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_returns_404_for_other_users_session(self, db):
        ex = _seed_exercise(db, name="Other Patch Ex")
        s = _seed_session(db, user_id=OTHER_UID)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.patch(
                f"/api/workouts/{s.id}",
                json={"notes": "nope"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/workouts/{session_id}
# ---------------------------------------------------------------------------


class TestDeleteWorkout:
    def test_requires_auth(self):
        r = client.delete(f"/api/workouts/{uuid.uuid4()}")
        assert r.status_code == 401

    def test_returns_404_for_nonexistent(self):
        with mock_firebase(), mock_auth():
            r = client.delete(f"/api/workouts/{uuid.uuid4()}", headers=auth_headers())
        assert r.status_code == 404

    def test_soft_deletes_session(self, db):
        ex = _seed_exercise(db, name="Delete Session Ex")
        s = _seed_session(db)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.delete(f"/api/workouts/{s.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 204

        # Verify deleted_at is now set (soft delete, not hard delete)
        db.refresh(s)
        assert s.deleted_at is not None

    def test_deleted_session_no_longer_returned_by_list(self, db):
        ex = _seed_exercise(db, name="Delete Then List Ex")
        s = _seed_session(db)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            client.delete(f"/api/workouts/{s.id}", headers=auth_headers())
            r = client.get("/api/workouts", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_returns_404_for_already_deleted(self, db):
        ex = _seed_exercise(db, name="Double Delete Ex")
        s = _seed_session(db, deleted=True)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.delete(f"/api/workouts/{s.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_returns_404_for_other_users_session(self, db):
        ex = _seed_exercise(db, name="Other Delete Ex")
        s = _seed_session(db, user_id=OTHER_UID)
        _seed_log(db, s, ex)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.delete(f"/api/workouts/{s.id}", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404
