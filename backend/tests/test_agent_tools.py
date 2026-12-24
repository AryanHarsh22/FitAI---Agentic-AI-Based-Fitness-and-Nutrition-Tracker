"""Tests for LangChain @tool wrappers in app/agents/tools/.

Verifies:
1. Each tool carries the correct ``.name`` attribute assigned by the @tool decorator.
2. ``search_exercise`` returns a dict with exercise data when SessionLocal is mocked.
3. ``search_food`` returns an error dict when no match is found.
"""
from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Tool name assertions
# ---------------------------------------------------------------------------

class TestToolNames:
    """@tool decorator sets tool.name to the function name."""

    def test_search_food_name(self):
        from app.agents.tools.nutrition_tools import search_food
        assert search_food.name == "search_food"

    def test_log_meal_name(self):
        from app.agents.tools.nutrition_tools import log_meal
        assert log_meal.name == "log_meal"

    def test_get_daily_nutrition_name(self):
        from app.agents.tools.nutrition_tools import get_daily_nutrition
        assert get_daily_nutrition.name == "get_daily_nutrition"

    def test_get_weekly_nutrition_name(self):
        from app.agents.tools.nutrition_tools import get_weekly_nutrition
        assert get_weekly_nutrition.name == "get_weekly_nutrition"

    def test_log_workout_session_name(self):
        from app.agents.tools.workout_tools import log_workout_session
        assert log_workout_session.name == "log_workout_session"

    def test_get_workout_history_name(self):
        from app.agents.tools.workout_tools import get_workout_history
        assert get_workout_history.name == "get_workout_history"

    def test_get_exercise_history_name(self):
        from app.agents.tools.workout_tools import get_exercise_history
        assert get_exercise_history.name == "get_exercise_history"

    def test_search_exercise_name(self):
        from app.agents.tools.workout_tools import search_exercise
        assert search_exercise.name == "search_exercise"

    def test_get_user_profile_name(self):
        from app.agents.tools.profile_tools import get_user_profile
        assert get_user_profile.name == "get_user_profile"

    def test_get_body_metrics_name(self):
        from app.agents.tools.profile_tools import get_body_metrics
        assert get_body_metrics.name == "get_body_metrics"

    def test_log_body_metric_name(self):
        from app.agents.tools.profile_tools import log_body_metric
        assert log_body_metric.name == "log_body_metric"


# ---------------------------------------------------------------------------
# search_exercise — mocked SessionLocal
# ---------------------------------------------------------------------------

class TestSearchExercise:
    """search_exercise returns a dict with exercise data from the DB."""

    def _make_mock_exercise(self, name: str = "Bench Press", muscle: str = "chest"):
        """Build a mock Exercise ORM object."""
        ex = MagicMock()
        ex.id = uuid.uuid4()
        ex.name = name
        ex.muscle_group = MagicMock()
        ex.muscle_group.value = muscle
        ex.equipment = "barbell"
        ex.secondary_muscles = ["triceps", "shoulders"]
        return ex

    def test_returns_dict_with_results_key(self):
        from app.agents.tools.workout_tools import search_exercise

        mock_exercise = self._make_mock_exercise()

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            mock_exercise
        ]

        with patch("app.agents.tools.workout_tools.SessionLocal", return_value=mock_session):
            result = search_exercise.invoke({"query": "bench"})

        assert isinstance(result, dict)
        assert "results" in result
        assert "total" in result
        assert result["total"] == 1

    def test_result_contains_exercise_fields(self):
        from app.agents.tools.workout_tools import search_exercise

        mock_exercise = self._make_mock_exercise("Bench Press", "chest")

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            mock_exercise
        ]

        with patch("app.agents.tools.workout_tools.SessionLocal", return_value=mock_session):
            result = search_exercise.invoke({"query": "bench"})

        first = result["results"][0]
        assert first["name"] == "Bench Press"
        assert first["muscle_group"] == "chest"
        assert first["equipment"] == "barbell"
        assert "exercise_id" in first

    def test_empty_results_when_no_match(self):
        from app.agents.tools.workout_tools import search_exercise

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        with patch("app.agents.tools.workout_tools.SessionLocal", return_value=mock_session):
            result = search_exercise.invoke({"query": "nonexistent_exercise_xyz"})

        assert result["total"] == 0
        assert result["results"] == []

    def test_session_is_closed_after_call(self):
        from app.agents.tools.workout_tools import search_exercise

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        with patch("app.agents.tools.workout_tools.SessionLocal", return_value=mock_session):
            search_exercise.invoke({"query": "bench"})

        mock_session.close.assert_called_once()

    def test_returns_error_dict_on_db_failure(self):
        from app.agents.tools.workout_tools import search_exercise

        mock_session = MagicMock()
        mock_session.query.side_effect = RuntimeError("DB connection refused")

        with patch("app.agents.tools.workout_tools.SessionLocal", return_value=mock_session):
            result = search_exercise.invoke({"query": "bench"})

        assert "error" in result
        assert "DB connection refused" in result["error"]


# ---------------------------------------------------------------------------
# search_food — mocked SessionLocal (cache-only)
# ---------------------------------------------------------------------------

class TestSearchFood:
    def _make_mock_food_item(self, name: str = "Chicken Breast"):
        item = MagicMock()
        item.name = name
        item.calories_per_100g = 165.0
        item.protein_per_100g = 31.0
        item.carbs_per_100g = 0.0
        item.fats_per_100g = 3.6
        item.fibre_per_100g = 0.0
        item.source = MagicMock()
        item.source.value = "custom"
        return item

    def test_returns_nutrition_data_on_cache_hit(self):
        from app.agents.tools.nutrition_tools import search_food

        mock_item = self._make_mock_food_item("Chicken Breast")
        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = mock_item

        with patch("app.agents.tools.nutrition_tools.SessionLocal", return_value=mock_session):
            result = search_food.invoke({"food_name": "chicken", "quantity_g": 200.0})

        assert "food_name" in result
        assert result["food_name"] == "Chicken Breast"
        assert result["calories"] == pytest.approx(330.0)  # 165 * 200/100
        assert result["protein_g"] == pytest.approx(62.0)  # 31 * 200/100

    def test_returns_error_dict_on_cache_miss(self):
        from app.agents.tools.nutrition_tools import search_food

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = None

        with patch("app.agents.tools.nutrition_tools.SessionLocal", return_value=mock_session):
            result = search_food.invoke({"food_name": "unobtainium"})

        assert "error" in result

    def test_session_is_closed_after_call(self):
        from app.agents.tools.nutrition_tools import search_food

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = None

        with patch("app.agents.tools.nutrition_tools.SessionLocal", return_value=mock_session):
            search_food.invoke({"food_name": "anything"})

        # close() is called at least once — the tool's own session plus any
        # thread-based resolver sessions all use the same mock under the patch.
        mock_session.close.assert_called()
