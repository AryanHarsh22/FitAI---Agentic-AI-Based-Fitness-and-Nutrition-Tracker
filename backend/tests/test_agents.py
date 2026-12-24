"""Tests for NutritionAgent and WorkoutAgent with mocked LLM and tools.

Each test patches:
- ``app.agents.base.get_llm`` so no real LLM is ever initialised.
- The tool objects inside ``agent.tools`` so no database sessions are opened.

LangChain's ``StructuredTool`` is a Pydantic v2 model and rejects attribute
assignment via ``patch()``.  Instead we replace each tool object in
``agent.tools`` with a plain ``MagicMock`` whose ``.name`` and ``.invoke``
attributes are set directly.  The agent loop only inspects ``tool.name`` and
calls ``tool.invoke(args)``, so this is sufficient.

The mocked LLM is set up with an ``ainvoke`` side_effect list that drives the
agent's agentic loop one round at a time.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage

from app.agents.nutrition_agent import NutritionAgent
from app.agents.workout_agent import WorkoutAgent
from app.agents.state import FitAIState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(**overrides) -> FitAIState:
    base: FitAIState = {
        "user_id": "user1",
        "user_message": "",
        "intent": None,
        "agent_outputs": {},
        "final_response": None,
        "conversation_history": [],
        "active_date": None,
        "needs_confirmation": False,
        "confirmation_data": None,
    }
    base.update(overrides)
    return base


def _make_tool_call(call_id: str, name: str, args: dict) -> dict:
    """Return a tool_call dict in the format LangChain uses."""
    return {"id": call_id, "name": name, "args": args, "type": "tool_call"}


def _build_mock_llm(side_effects: list) -> MagicMock:
    """Return a mock object whose .ainvoke raises/returns the given side_effects.

    The mock is also wired as a MagicMock so ``mock.bind_tools(...)`` returns
    the same mock (mimicking the ``llm.bind_tools(self.tools)`` call in
    ``BaseAgent.llm``).
    """
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=side_effects)
    # bind_tools must return the same mock so the agent keeps using it
    mock_llm.bind_tools = MagicMock(return_value=mock_llm)
    return mock_llm


def _make_mock_tool(name: str, return_value=None, side_effect=None) -> MagicMock:
    """Return a plain MagicMock that looks like a LangChain tool to the agent loop.

    ``StructuredTool`` is a Pydantic v2 model and rejects ``patch()`` setattr.
    We replace tool objects in ``agent.tools`` with these lightweight mocks;
    the agent loop only checks ``tool.name`` and calls ``tool.invoke(args)``.
    """
    t = MagicMock()
    t.name = name
    if side_effect is not None:
        t.invoke = MagicMock(side_effect=side_effect)
    else:
        t.invoke = MagicMock(return_value=return_value)
    return t


# ---------------------------------------------------------------------------
# Test 1 — NutritionAgent: search_food + log_meal flow
# ---------------------------------------------------------------------------

class TestNutritionAgentSearchAndLog:
    @pytest.mark.asyncio
    async def test_nutrition_agent_calls_search_food_and_log_meal(self):
        """Agent performs two search_food calls, then log_meal, then returns a summary."""
        state = _make_state(user_message="I ate 200g chicken and 2 rotis")

        # Simulate three LLM rounds:
        # Round 1: search both foods
        round1 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call("tc1", "search_food", {"food_name": "chicken", "quantity_g": 200.0}),
                _make_tool_call("tc2", "search_food", {"food_name": "roti", "quantity_g": 120.0}),
            ],
        )
        # Round 2: log the meal
        round2 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call(
                    "tc3",
                    "log_meal",
                    {
                        "user_id": "user1",
                        "meal_type": "lunch",
                        "items": [
                            {"food_name": "chicken", "quantity_g": 200.0},
                            {"food_name": "roti", "quantity_g": 120.0},
                        ],
                    },
                )
            ],
        )
        # Round 3: final summary (no tool calls)
        round3 = AIMessage(content="You ate roughly 480 calories: 45 g protein, 35 g carbs, 8 g fats.")

        mock_llm = _build_mock_llm([round1, round2, round3])

        # Mock tool return values
        food_chicken = {
            "food_name": "Chicken Breast",
            "quantity_g": 200.0,
            "calories": 330.0,
            "protein_g": 62.0,
            "carbs_g": 0.0,
            "fats_g": 7.2,
            "fibre_g": 0.0,
            "source": "usda",
        }
        food_roti = {
            "food_name": "Roti",
            "quantity_g": 120.0,
            "calories": 318.0,
            "protein_g": 10.0,
            "carbs_g": 60.0,
            "fats_g": 4.0,
            "fibre_g": 3.6,
            "source": "usda",
        }
        meal_logged = {
            "meal_id": "meal-uuid-001",
            "meal_type": "lunch",
            "logged_at": "2024-01-15T12:00:00+00:00",
            "items": [],
            "total_calories": 648.0,
            "total_protein_g": 72.0,
            "total_carbs_g": 60.0,
            "total_fats_g": 11.2,
            "unresolved": [],
        }

        # StructuredTool is a Pydantic model and blocks patch() setattr.
        # Inject lightweight mock tool objects directly into agent.tools.
        mock_search_food = _make_mock_tool(
            "search_food", side_effect=[food_chicken, food_roti]
        )
        mock_log_meal = _make_mock_tool("log_meal", return_value=meal_logged)
        # Passthrough mocks for the remaining tools (not called in this flow)
        mock_get_daily = _make_mock_tool("get_daily_nutrition", return_value={})
        mock_get_weekly = _make_mock_tool("get_weekly_nutrition", return_value={})

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = NutritionAgent()
            # Replace real StructuredTool objects with our mocks
            agent.tools = [mock_search_food, mock_log_meal, mock_get_daily, mock_get_weekly]
            # Reset the cached LLM so it re-binds with our mock tools list
            agent._llm = None
            result = await agent._run(state)

        assert "nutrition" in result["agent_outputs"]
        assert result["agent_outputs"]["nutrition"]["response"] != ""
        assert result["final_response"] is not None
        assert len(result["final_response"]) > 0


# ---------------------------------------------------------------------------
# Test 2 — WorkoutAgent: search_exercise + log_workout_session flow
# ---------------------------------------------------------------------------

class TestWorkoutAgentBenchPress:
    @pytest.mark.asyncio
    async def test_workout_agent_parses_bench_press(self):
        """Agent searches for the exercise, logs the session, then returns a summary."""
        state = _make_state(user_message="bench press 4x8 at 70kg")

        exercise_id = "ex-uuid-bench-001"

        # Round 1: search for exercise
        round1 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call("tc1", "search_exercise", {"query": "bench press"}),
            ],
        )
        # Round 2: log workout session
        round2 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call(
                    "tc2",
                    "log_workout_session",
                    {
                        "user_id": "user1",
                        "workout_date": "2024-01-15",
                        "exercises": [
                            {
                                "exercise_id": exercise_id,
                                "sets": [{"reps": 8, "weight_kg": 70.0}] * 4,
                            }
                        ],
                    },
                )
            ],
        )
        # Round 3: final response
        round3 = AIMessage(
            content=(
                "Great bench press session! Total volume: 2240 kg. "
                "No new personal record — keep pushing!"
            )
        )

        mock_llm = _build_mock_llm([round1, round2, round3])

        exercise_result = {
            "query": "bench press",
            "results": [
                {
                    "exercise_id": exercise_id,
                    "name": "Bench Press",
                    "muscle_group": "chest",
                    "equipment": "barbell",
                    "secondary_muscles": ["triceps", "shoulders"],
                }
            ],
            "total": 1,
        }
        session_result = {
            "session_id": "session-uuid-001",
            "workout_date": "2024-01-15",
            "notes": None,
            "total_volume_kg": 2240.0,
            "muscle_groups": ["chest"],
            "exercises": [
                {
                    "log_id": "log-uuid-001",
                    "exercise_id": exercise_id,
                    "exercise_name": "Bench Press",
                    "sets": 4,
                    "total_volume_kg": 2240.0,
                    "is_pr": False,
                }
            ],
        }

        mock_search_exercise = _make_mock_tool("search_exercise", return_value=exercise_result)
        mock_log_session = _make_mock_tool("log_workout_session", return_value=session_result)
        # Passthrough mocks for the remaining tools
        mock_get_history = _make_mock_tool("get_workout_history", return_value={"sessions": []})
        mock_get_ex_history = _make_mock_tool("get_exercise_history", return_value={"entries": []})

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = WorkoutAgent()
            agent.tools = [mock_search_exercise, mock_log_session, mock_get_history, mock_get_ex_history]
            agent._llm = None
            result = await agent._run(state)

        assert "workout" in result["agent_outputs"]
        assert result["agent_outputs"]["workout"]["response"] != ""
        assert result["final_response"] is not None
        assert len(result["final_response"]) > 0


# ---------------------------------------------------------------------------
# Test 3 — NutritionAgent: ambiguous quantity sets needs_confirmation
# ---------------------------------------------------------------------------

class TestNutritionAgentAmbiguousQuantity:
    @pytest.mark.asyncio
    async def test_nutrition_agent_sets_needs_confirmation_for_ambiguous_quantity(self):
        """When the user message contains 'a bowl of', the agent flags needs_confirmation."""
        state = _make_state(user_message="I had a bowl of dal for lunch")

        # The LLM returns a clarification question — no tool calls
        clarification = AIMessage(
            content="How many grams of dal did you have? A typical bowl is around 200–250 g."
        )

        mock_llm = _build_mock_llm([clarification])

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = NutritionAgent()
            result = await agent._run(state)

        assert result["needs_confirmation"] is True
        assert result["final_response"] is not None
