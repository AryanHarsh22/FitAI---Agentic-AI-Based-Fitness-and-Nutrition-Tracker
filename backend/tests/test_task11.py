"""Tests for Task 11 — ProgressAgent, RecommendationAgent, router, and graph.

Mocking strategy (same as test_agents.py):
- ``app.agents.base.get_llm`` is patched to prevent real LLM calls.
- ``app.agents.router.get_llm`` is patched for the router node.
- Agent tools are replaced with lightweight MagicMock objects.
- ``SessionLocal`` in progress_tools is mocked to avoid DB hits.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage

from app.agents.progress_agent import ProgressAgent
from app.agents.recommendation_agent import RecommendationAgent
from app.agents.router import classify_intent
from app.agents.graph import route_by_intent, build_graph
from app.agents.state import FitAIState


# ---------------------------------------------------------------------------
# Helpers (shared with test_agents.py style)
# ---------------------------------------------------------------------------

def _make_state(**overrides) -> FitAIState:
    base: FitAIState = {
        "user_id": "user-task11",
        "user_message": "",
        "intent": None,
        "agent_outputs": {},
        "final_response": None,
        "conversation_history": [],
        "active_date": "2024-01-15",
        "needs_confirmation": False,
        "confirmation_data": None,
    }
    base.update(overrides)
    return base


def _make_tool_call(call_id: str, name: str, args: dict) -> dict:
    return {"id": call_id, "name": name, "args": args, "type": "tool_call"}


def _build_mock_llm(side_effects: list) -> MagicMock:
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(side_effect=side_effects)
    mock_llm.bind_tools = MagicMock(return_value=mock_llm)
    return mock_llm


def _make_mock_tool(name: str, return_value=None, side_effect=None) -> MagicMock:
    t = MagicMock()
    t.name = name
    if side_effect is not None:
        t.invoke = MagicMock(side_effect=side_effect)
    else:
        t.invoke = MagicMock(return_value=return_value)
    return t


# ---------------------------------------------------------------------------
# 1. ProgressAgent — calls both tools and writes agent_outputs["progress"]
# ---------------------------------------------------------------------------

class TestProgressAgent:
    @pytest.mark.asyncio
    async def test_progress_agent_fetches_data_and_returns_summary(self):
        state = _make_state(user_message="How did I do this week?")

        nutrition_data = {
            "days_with_data": 5,
            "average": {"calories": 1950.0, "protein_g": 145.0},
            "targets": {"daily_calorie_target": 2100.0},
            "days": [],
        }
        consistency_data = {
            "sessions_last_7_days": 3,
            "sessions_last_28_days": 10,
            "total_volume_kg_last_7_days": 6500.0,
            "recent_prs": [{"exercise_name": "Deadlift", "total_volume_kg": 2800.0}],
            "weeks": [],
        }

        # Round 1: fetch both data sources
        round1 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call("tc1", "get_weekly_nutrition_summary", {"user_id": "user-task11"}),
                _make_tool_call("tc2", "get_workout_consistency", {"user_id": "user-task11"}),
            ],
        )
        # Round 2: final summary
        round2 = AIMessage(
            content=(
                "This week you logged 5 out of 7 days, averaging 1950 kcal (target 2100). "
                "You hit the gym 3 times and set a deadlift PR. Keep it up!"
            )
        )

        mock_llm = _build_mock_llm([round1, round2])
        mock_nutrition_tool = _make_mock_tool("get_weekly_nutrition_summary", return_value=nutrition_data)
        mock_consistency_tool = _make_mock_tool("get_workout_consistency", return_value=consistency_data)

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = ProgressAgent()
            agent.tools = [mock_nutrition_tool, mock_consistency_tool]
            agent._llm = None
            result = await agent._run(state)

        assert "progress" in result["agent_outputs"]
        assert result["agent_outputs"]["progress"]["response"] != ""
        assert result["final_response"] is not None
        mock_nutrition_tool.invoke.assert_called_once()
        mock_consistency_tool.invoke.assert_called_once()

    @pytest.mark.asyncio
    async def test_progress_agent_handles_tool_error(self):
        """ProgressAgent should still return a response even if a tool returns an error."""
        state = _make_state(user_message="Show me my progress")

        round1 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call("tc1", "get_weekly_nutrition_summary", {"user_id": "user-task11"}),
            ],
        )
        round2 = AIMessage(content="I couldn't retrieve your nutrition data, but I can see you're making progress!")

        mock_llm = _build_mock_llm([round1, round2])
        mock_tool = _make_mock_tool("get_weekly_nutrition_summary", return_value={"error": "DB unavailable"})
        mock_consistency = _make_mock_tool("get_workout_consistency", return_value={"error": "DB unavailable"})

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = ProgressAgent()
            agent.tools = [mock_tool, mock_consistency]
            agent._llm = None
            result = await agent._run(state)

        assert result["final_response"] is not None
        assert len(result["final_response"]) > 0


# ---------------------------------------------------------------------------
# 2. RecommendationAgent — synthesises agent_outputs and calls save_ai_insight
# ---------------------------------------------------------------------------

class TestRecommendationAgent:
    @pytest.mark.asyncio
    async def test_recommendation_agent_saves_insight(self):
        """Agent produces numbered recommendations and calls save_ai_insight."""
        state = _make_state(
            user_message="Give me recommendations",
            agent_outputs={
                "progress": {
                    "response": "You averaged 1950 kcal (target 2100). 3 workouts this week."
                }
            },
        )

        recommendations = (
            "1. Increase your daily calories by 150 kcal to close the 150 kcal gap.\n"
            "2. Add a 4th workout session — you have capacity on Thursday.\n"
            "3. Great job on the Deadlift PR! Aim for 125 kg next week."
        )

        # Round 1: LLM produces recommendations and calls save_ai_insight
        round1 = AIMessage(
            content="",
            tool_calls=[
                _make_tool_call(
                    "tc1",
                    "save_ai_insight",
                    {
                        "user_id": "user-task11",
                        "content": recommendations,
                        "agents_used": "progress,recommendation",
                    },
                )
            ],
        )
        # Round 2: confirmation
        round2 = AIMessage(content=recommendations)

        mock_llm = _build_mock_llm([round1, round2])
        saved_insight = {
            "id": "insight-uuid-001",
            "content": recommendations,
            "insight_type": "weekly",
            "agents_used": "progress,recommendation",
            "created_at": "2024-01-15T12:00:00+00:00",
        }
        mock_save = _make_mock_tool("save_ai_insight", return_value=saved_insight)

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = RecommendationAgent()
            agent.tools = [mock_save]
            agent._llm = None
            result = await agent._run(state)

        assert "recommendation" in result["agent_outputs"]
        assert result["final_response"] is not None
        mock_save.invoke.assert_called_once()

    @pytest.mark.asyncio
    async def test_recommendation_agent_includes_agent_outputs_in_prompt(self):
        """The HumanMessage sent to the LLM must contain a JSON snapshot of agent_outputs."""
        state = _make_state(
            user_message="What should I work on?",
            agent_outputs={
                "nutrition": {"response": "Avg 2000 kcal/day"},
                "workout": {"response": "3 sessions, bench PR"},
            },
        )

        final_reply = AIMessage(content="1. Eat more protein.\n2. Add a cardio session.")
        mock_llm = _build_mock_llm([final_reply])

        captured_messages = []

        async def capture_ainvoke(messages):
            captured_messages.extend(messages)
            return final_reply

        mock_llm.ainvoke = AsyncMock(side_effect=capture_ainvoke)

        with patch("app.agents.base.get_llm", return_value=mock_llm):
            agent = RecommendationAgent()
            agent.tools = []
            agent._llm = None
            await agent._run(state)

        # The human message should contain the agent_outputs JSON
        human_messages = [m for m in captured_messages if hasattr(m, "type") and m.type == "human"]
        assert human_messages, "No HumanMessage found in captured messages"
        combined = " ".join(m.content for m in human_messages)
        assert "nutrition" in combined
        assert "workout" in combined


# ---------------------------------------------------------------------------
# 3. Router — intent classification
# ---------------------------------------------------------------------------

class TestRouter:
    @pytest.mark.asyncio
    async def test_router_classifies_log_food(self):
        state = _make_state(user_message="I ate 200g chicken breast for lunch")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="log_food"))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "log_food"

    @pytest.mark.asyncio
    async def test_router_classifies_log_workout(self):
        state = _make_state(user_message="bench press 4x8 at 70kg today")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="log_workout"))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "log_workout"

    @pytest.mark.asyncio
    async def test_router_classifies_progress_analysis(self):
        state = _make_state(user_message="How did I do this week overall?")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="progress_analysis"))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "progress_analysis"

    @pytest.mark.asyncio
    async def test_router_classifies_recommendation(self):
        state = _make_state(user_message="What should I focus on improving?")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="recommendation"))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "recommendation"

    @pytest.mark.asyncio
    async def test_router_defaults_to_general_on_unknown_label(self):
        """If the LLM returns an unrecognised label, intent should be 'general'."""
        state = _make_state(user_message="Hello!")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="unknown_label"))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "general"

    @pytest.mark.asyncio
    async def test_router_defaults_to_general_on_llm_failure(self):
        """If the LLM raises an exception, intent should fall back to 'general'."""
        state = _make_state(user_message="Hi there")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(side_effect=RuntimeError("LLM unavailable"))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "general"

    @pytest.mark.asyncio
    async def test_router_strips_punctuation_from_label(self):
        """Labels with trailing punctuation like 'log_food.' should still resolve."""
        state = _make_state(user_message="I had some oats")
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=AIMessage(content="log_food."))
        with patch("app.agents.router.get_llm", return_value=mock_llm):
            result = await classify_intent(state)
        assert result["intent"] == "log_food"


# ---------------------------------------------------------------------------
# 4. route_by_intent — edge routing function
# ---------------------------------------------------------------------------

class TestRouteByIntent:
    def test_log_food_routes_to_nutrition(self):
        state = _make_state(intent="log_food")
        assert route_by_intent(state) == "nutrition_agent"

    def test_query_nutrition_routes_to_nutrition(self):
        state = _make_state(intent="query_nutrition")
        assert route_by_intent(state) == "nutrition_agent"

    def test_log_workout_routes_to_workout(self):
        state = _make_state(intent="log_workout")
        assert route_by_intent(state) == "workout_agent"

    def test_query_workout_routes_to_workout(self):
        state = _make_state(intent="query_workout")
        assert route_by_intent(state) == "workout_agent"

    def test_profile_management_routes_to_profile(self):
        state = _make_state(intent="profile_management")
        assert route_by_intent(state) == "profile_agent"

    def test_progress_analysis_routes_to_progress(self):
        state = _make_state(intent="progress_analysis")
        assert route_by_intent(state) == "progress_agent"

    def test_recommendation_routes_to_recommendation(self):
        state = _make_state(intent="recommendation")
        assert route_by_intent(state) == "recommendation_agent"

    def test_general_routes_to_general(self):
        state = _make_state(intent="general")
        assert route_by_intent(state) == "general_agent"

    def test_unknown_intent_routes_to_general(self):
        state = _make_state(intent="something_weird")
        assert route_by_intent(state) == "general_agent"

    def test_missing_intent_routes_to_general(self):
        state = _make_state()  # intent=None
        assert route_by_intent(state) == "general_agent"


# ---------------------------------------------------------------------------
# 5. Graph — end-to-end invocation with mocked LLM
# ---------------------------------------------------------------------------

class TestGraph:
    @pytest.mark.asyncio
    async def test_graph_routes_nutrition_message(self):
        """Full graph invocation: router → nutrition_agent → END."""
        state = _make_state(user_message="I ate oats for breakfast")

        # Router LLM returns "log_food"
        router_llm = MagicMock()
        router_llm.ainvoke = AsyncMock(return_value=AIMessage(content="log_food"))

        # NutritionAgent LLM returns direct answer (no tool calls)
        nutrition_response = AIMessage(content="Oats logged: ~300 kcal, 10 g protein.")
        agent_llm = MagicMock()
        agent_llm.ainvoke = AsyncMock(return_value=nutrition_response)
        agent_llm.bind_tools = MagicMock(return_value=agent_llm)

        def mock_get_llm(temperature=0.1):
            # Router calls get_llm with temperature=0.0; agents use temperature > 0
            if temperature == 0.0:
                return router_llm
            return agent_llm

        with patch("app.agents.router.get_llm", side_effect=mock_get_llm):
            with patch("app.agents.base.get_llm", return_value=agent_llm):
                graph = build_graph()
                result = await graph.ainvoke(state)

        assert result["intent"] == "log_food"
        assert result["final_response"] is not None
        assert len(result["final_response"]) > 0

    @pytest.mark.asyncio
    async def test_graph_routes_general_message(self):
        """Full graph invocation: router → general_agent → END."""
        state = _make_state(user_message="Hello, how are you?")

        # Router returns "general"
        router_llm = MagicMock()
        router_llm.ainvoke = AsyncMock(return_value=AIMessage(content="general"))

        # General agent LLM
        general_llm = MagicMock()
        general_llm.ainvoke = AsyncMock(
            return_value=AIMessage(content="Hi! I'm your fitness assistant. How can I help?")
        )

        with patch("app.agents.router.get_llm", return_value=router_llm):
            with patch("app.agents.graph.get_llm", return_value=general_llm):
                with patch("app.agents.base.get_llm", return_value=general_llm):
                    graph = build_graph()
                    result = await graph.ainvoke(state)

        assert result["intent"] == "general"
        assert result["final_response"] is not None

    @pytest.mark.asyncio
    async def test_graph_routes_progress_message(self):
        """Full graph invocation: router → progress_agent → END."""
        state = _make_state(user_message="How did I do this week?")

        router_llm = MagicMock()
        router_llm.ainvoke = AsyncMock(return_value=AIMessage(content="progress_analysis"))

        progress_response = AIMessage(
            content="You logged 5 days this week. Great consistency!"
        )
        agent_llm = MagicMock()
        agent_llm.ainvoke = AsyncMock(return_value=progress_response)
        agent_llm.bind_tools = MagicMock(return_value=agent_llm)

        with patch("app.agents.router.get_llm", return_value=router_llm):
            with patch("app.agents.base.get_llm", return_value=agent_llm):
                graph = build_graph()
                result = await graph.ainvoke(state)

        assert result["intent"] == "progress_analysis"
        assert "progress" in result["agent_outputs"]
        assert result["final_response"] is not None


# ---------------------------------------------------------------------------
# 6. Progress tools — unit tests with mocked SessionLocal
# ---------------------------------------------------------------------------

class TestProgressTools:
    def test_get_weekly_nutrition_summary_returns_error_on_db_failure(self):
        """Tool returns {"error": ...} dict when the DB session raises."""
        from app.agents.tools.progress_tools import get_weekly_nutrition_summary

        mock_db = MagicMock()
        mock_db.query.side_effect = RuntimeError("DB down")

        with patch("app.agents.tools.progress_tools.SessionLocal", return_value=mock_db):
            result = get_weekly_nutrition_summary.invoke({"user_id": "u1"})

        assert "error" in result

    def test_get_workout_consistency_returns_error_on_db_failure(self):
        """Tool returns {"error": ...} dict when the DB session raises."""
        from app.agents.tools.progress_tools import get_workout_consistency

        mock_db = MagicMock()
        mock_db.query.side_effect = RuntimeError("DB down")

        with patch("app.agents.tools.progress_tools.SessionLocal", return_value=mock_db):
            result = get_workout_consistency.invoke({"user_id": "u1"})

        assert "error" in result

    def test_save_ai_insight_returns_error_on_db_failure(self):
        """Tool returns {"error": ...} dict when the DB session raises."""
        from app.agents.tools.progress_tools import save_ai_insight

        mock_db = MagicMock()
        mock_db.add.side_effect = RuntimeError("DB down")

        with patch("app.agents.tools.progress_tools.SessionLocal", return_value=mock_db):
            result = save_ai_insight.invoke({"user_id": "u1", "content": "test"})

        assert "error" in result

    def test_get_weekly_nutrition_summary_tool_name(self):
        from app.agents.tools.progress_tools import get_weekly_nutrition_summary
        assert get_weekly_nutrition_summary.name == "get_weekly_nutrition_summary"

    def test_get_workout_consistency_tool_name(self):
        from app.agents.tools.progress_tools import get_workout_consistency
        assert get_workout_consistency.name == "get_workout_consistency"

    def test_save_ai_insight_tool_name(self):
        from app.agents.tools.progress_tools import save_ai_insight
        assert save_ai_insight.name == "save_ai_insight"
