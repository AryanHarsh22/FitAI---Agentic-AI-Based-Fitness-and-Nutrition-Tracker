"""Task 8 — Body Metrics API tests."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app
from app.models.metrics import BodyMetric
from app.models.user import (
    ActivityLevel,
    FitnessGoal,
    FitnessGoalType,
    FitnessProfile,
    NutritionTarget,
    Sex,
)

client = TestClient(app, raise_server_exceptions=False)

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

TEST_UID = "metrics_test_uid"
OTHER_UID = "metrics_other_uid"


def auth_headers() -> dict:
    return {"Authorization": "Bearer mock.token"}


def mock_auth(uid: str = TEST_UID):
    return patch(
        "app.core.firebase.auth.verify_id_token",
        return_value={"uid": uid, "email": f"{uid}@test.com"},
    )


def mock_firebase():
    return patch("app.core.firebase._get_firebase_app", return_value=MagicMock())


# ---------------------------------------------------------------------------
# DB seed helpers
# ---------------------------------------------------------------------------

def _seed_metric(
    db,
    user_id: str = TEST_UID,
    weight_kg: float = 80.0,
    measured_at: datetime | None = None,
) -> BodyMetric:
    if measured_at is None:
        measured_at = datetime.now(timezone.utc)
    m = BodyMetric(
        user_id=user_id,
        weight_kg=Decimal(str(weight_kg)),
        measured_at=measured_at,
    )
    db.add(m)
    db.flush()
    return m


def _seed_profile(db, user_id: str = TEST_UID, current_weight_kg: float = 80.0) -> FitnessProfile:
    profile = FitnessProfile(
        user_id=user_id,
        age=25,
        height_cm=175.0,
        start_weight_kg=current_weight_kg,
        current_weight_kg=current_weight_kg,
        sex=Sex.male,
        activity_level=ActivityLevel.moderately_active,
    )
    db.add(profile)
    db.flush()
    return profile


# ---------------------------------------------------------------------------
# POST /api/body-metrics
# ---------------------------------------------------------------------------

class TestCreateBodyMetric:
    def test_requires_auth(self):
        r = client.post("/api/body-metrics", json={"weight_kg": 80.0})
        assert r.status_code == 401

    def test_creates_entry_returns_201(self, db):
        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.post(
                "/api/body-metrics",
                json={"weight_kg": 75.5},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 201
        data = r.json()
        assert data["weight_kg"] == pytest.approx(75.5)
        assert "id" in data
        assert "measured_at" in data

    def test_measured_at_defaults_to_now_when_omitted(self, db):
        before = datetime.now(timezone.utc)
        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.post(
                "/api/body-metrics",
                json={"weight_kg": 70.0},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()
        after = datetime.now(timezone.utc)

        assert r.status_code == 201
        returned_at = datetime.fromisoformat(r.json()["measured_at"].replace("Z", "+00:00"))
        assert before <= returned_at <= after

    def test_optional_fields_persisted(self, db):
        payload = {
            "weight_kg": 80.0,
            "body_fat_pct": 15.5,
            "waist_cm": 82.0,
            "chest_cm": 100.0,
            "arm_cm": 35.0,
            "notes": "Morning reading",
        }
        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.post("/api/body-metrics", json=payload, headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 201
        data = r.json()
        assert data["body_fat_pct"] == pytest.approx(15.5)
        assert data["waist_cm"] == pytest.approx(82.0)
        assert data["notes"] == "Morning reading"

    def test_updates_fitness_profile_current_weight(self, db):
        """POSTing a new body metric updates FitnessProfile.current_weight_kg."""
        profile = _seed_profile(db, user_id=TEST_UID, current_weight_kg=80.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.post(
                "/api/body-metrics",
                json={"weight_kg": 77.3},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 201
        # Reload from DB to verify the side-effect
        db.refresh(profile)
        assert float(profile.current_weight_kg) == pytest.approx(77.3)

    def test_no_profile_still_creates_metric(self, db):
        """Creating a metric without an existing profile succeeds (no side-effect needed)."""
        with mock_firebase(), mock_auth("no_profile_metrics_uid"):
            app.dependency_overrides[get_db] = lambda: db
            r = client.post(
                "/api/body-metrics",
                json={"weight_kg": 65.0},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 201
        assert r.json()["weight_kg"] == pytest.approx(65.0)

    def test_requires_weight_kg(self, db):
        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.post(
                "/api/body-metrics",
                json={"body_fat_pct": 15.0},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/body-metrics
# ---------------------------------------------------------------------------

class TestListBodyMetrics:
    def test_requires_auth(self):
        r = client.get("/api/body-metrics")
        assert r.status_code == 401

    def test_returns_empty_list_when_no_entries(self, db):
        with mock_firebase(), mock_auth("empty_metrics_uid"):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/body-metrics", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_returns_own_entries_in_ascending_order(self, db):
        t1 = datetime(2024, 1, 10, 8, 0, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 1, 15, 8, 0, 0, tzinfo=timezone.utc)
        t3 = datetime(2024, 1, 20, 8, 0, 0, tzinfo=timezone.utc)
        # Insert out of order to confirm sorting
        m3 = _seed_metric(db, weight_kg=79.0, measured_at=t3)
        m1 = _seed_metric(db, weight_kg=81.0, measured_at=t1)
        m2 = _seed_metric(db, weight_kg=80.0, measured_at=t2)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/body-metrics", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        ids = [item["id"] for item in r.json()]
        assert ids == [str(m1.id), str(m2.id), str(m3.id)]

    def test_does_not_return_other_users_entries(self, db):
        _seed_metric(db, user_id=OTHER_UID, weight_kg=70.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/body-metrics", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert r.json() == []

    def test_date_range_filter_start_date(self, db):
        t_before = datetime(2024, 2, 5, 8, 0, 0, tzinfo=timezone.utc)
        t_in = datetime(2024, 2, 10, 8, 0, 0, tzinfo=timezone.utc)
        _seed_metric(db, weight_kg=81.0, measured_at=t_before)
        m_in = _seed_metric(db, weight_kg=80.0, measured_at=t_in)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(
                "/api/body-metrics",
                params={"start_date": "2024-02-10"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["id"] == str(m_in.id)

    def test_date_range_filter_end_date(self, db):
        t_in = datetime(2024, 3, 5, 8, 0, 0, tzinfo=timezone.utc)
        t_after = datetime(2024, 3, 15, 8, 0, 0, tzinfo=timezone.utc)
        m_in = _seed_metric(db, weight_kg=80.0, measured_at=t_in)
        _seed_metric(db, weight_kg=79.0, measured_at=t_after)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(
                "/api/body-metrics",
                params={"end_date": "2024-03-10"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["id"] == str(m_in.id)

    def test_date_range_filter_both_dates(self, db):
        """Only entries within [start, end] inclusive are returned."""
        t_before = datetime(2024, 4, 1, 8, 0, 0, tzinfo=timezone.utc)
        t_in1 = datetime(2024, 4, 5, 8, 0, 0, tzinfo=timezone.utc)
        t_in2 = datetime(2024, 4, 9, 23, 59, 58, tzinfo=timezone.utc)
        t_after = datetime(2024, 4, 11, 8, 0, 0, tzinfo=timezone.utc)

        _seed_metric(db, weight_kg=82.0, measured_at=t_before)
        m1 = _seed_metric(db, weight_kg=81.0, measured_at=t_in1)
        m2 = _seed_metric(db, weight_kg=80.0, measured_at=t_in2)
        _seed_metric(db, weight_kg=79.0, measured_at=t_after)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(
                "/api/body-metrics",
                params={"start_date": "2024-04-05", "end_date": "2024-04-10"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        ids = [item["id"] for item in r.json()]
        assert str(m1.id) in ids
        assert str(m2.id) in ids
        assert len(ids) == 2

    def test_end_date_inclusive_at_235959(self, db):
        """An entry at 23:59:59 on end_date must be included."""
        last_second = datetime(2024, 5, 15, 23, 59, 59, tzinfo=timezone.utc)
        m = _seed_metric(db, weight_kg=78.0, measured_at=last_second)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get(
                "/api/body-metrics",
                params={"start_date": "2024-05-15", "end_date": "2024-05-15"},
                headers=auth_headers(),
            )
            app.dependency_overrides.clear()

        assert r.status_code == 200
        assert len(r.json()) == 1
        assert r.json()[0]["id"] == str(m.id)


# ---------------------------------------------------------------------------
# GET /api/body-metrics/latest
# ---------------------------------------------------------------------------

class TestGetLatestBodyMetric:
    def test_requires_auth(self):
        r = client.get("/api/body-metrics/latest")
        assert r.status_code == 401

    def test_returns_404_when_no_entries(self, db):
        with mock_firebase(), mock_auth("latest_no_data_uid"):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/body-metrics/latest", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404

    def test_returns_most_recent_entry(self, db):
        t_old = datetime(2024, 6, 1, 8, 0, 0, tzinfo=timezone.utc)
        t_new = datetime(2024, 6, 15, 8, 0, 0, tzinfo=timezone.utc)
        _seed_metric(db, weight_kg=80.0, measured_at=t_old)
        m_latest = _seed_metric(db, weight_kg=76.5, measured_at=t_new)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/body-metrics/latest", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 200
        data = r.json()
        assert data["id"] == str(m_latest.id)
        assert data["weight_kg"] == pytest.approx(76.5)

    def test_does_not_return_other_users_latest(self, db):
        _seed_metric(db, user_id=OTHER_UID, weight_kg=90.0)
        db.commit()

        with mock_firebase(), mock_auth(TEST_UID):
            app.dependency_overrides[get_db] = lambda: db
            r = client.get("/api/body-metrics/latest", headers=auth_headers())
            app.dependency_overrides.clear()

        assert r.status_code == 404
