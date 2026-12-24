"""LangGraph StateGraph definition for FitAI.

The graph has seven nodes:

    router  →  (intent-based edge)  →  profile_agent
                                    →  nutrition_agent
                                    →  workout_agent
                                    →  progress_agent
                                    →  recommendation_agent
                                    →  general_agent
    all domain nodes → END

Intent-to-node routing
----------------------
- log_food / query_nutrition  → nutrition_agent
- log_workout / query_workout → workout_agent
- profile_management          → profile_agent
- progress_analysis           → progress_agent
- recommendation              → recommendation_agent
- general / fallback          → general_agent

The ``general_agent`` is a lightweight inline node that answers with the LLM
directly, without any tools, for greetings and off-topic messages.
"""
from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph

from app.agents.base import extract_text
from app.agents.nutrition_agent import NutritionAgent
from app.agents.profile_agent import ProfileAgent
from app.agents.progress_agent import ProgressAgent
from app.agents.recommendation_agent import RecommendationAgent
from app.agents.router import classify_intent
from app.agents.state import FitAIState
from app.agents.workout_agent import WorkoutAgent
from app.core.llm import get_llm

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Agent singletons (instantiated once per process)
# ---------------------------------------------------------------------------
_profile_agent = ProfileAgent()
_nutrition_agent = NutritionAgent()
_workout_agent = WorkoutAgent()
_progress_agent = ProgressAgent()
_recommendation_agent = RecommendationAgent()


# ---------------------------------------------------------------------------
# General / fallback agent node
# ---------------------------------------------------------------------------

async def general_agent(state: FitAIState) -> FitAIState:
    """Handles greetings, general fitness Q&A, and off-topic messages."""
    try:
        llm = get_llm(temperature=0.4)
        messages = [
            SystemMessage(
                content=(
                    "You are FitAI, a friendly and knowledgeable fitness assistant. "
                    "Answer the user's question helpfully and concisely. "
                    "If the question is about logging meals or workouts, suggest they just "
                    "describe what they ate or did and you'll log it for them."
                )
            ),
            HumanMessage(content=state["user_message"]),
        ]
        response = await llm.ainvoke(messages)
        final_text = extract_text(response)
    except Exception as exc:  # noqa: BLE001
        logger.error("General agent failed: %s", exc)
        final_text = "I'm here to help with your fitness journey! What would you like to do?"

    state["agent_outputs"]["general"] = {"response": final_text}
    state["final_response"] = final_text
    return state


# ---------------------------------------------------------------------------
# Node wrappers for domain agents
# ---------------------------------------------------------------------------

async def run_profile_agent(state: FitAIState) -> FitAIState:
    return await _profile_agent.invoke(state)


async def run_nutrition_agent(state: FitAIState) -> FitAIState:
    return await _nutrition_agent.invoke(state)


async def run_workout_agent(state: FitAIState) -> FitAIState:
    return await _workout_agent.invoke(state)


async def run_progress_agent(state: FitAIState) -> FitAIState:
    return await _progress_agent.invoke(state)


async def run_recommendation_agent(state: FitAIState) -> FitAIState:
    return await _recommendation_agent.invoke(state)


# ---------------------------------------------------------------------------
# Routing function (edge condition)
# ---------------------------------------------------------------------------

def route_by_intent(state: FitAIState) -> str:
    """Return the name of the next node based on the classified intent."""
    intent = state.get("intent", "general")
    mapping = {
        "log_food": "nutrition_agent",
        "query_nutrition": "nutrition_agent",
        "log_workout": "workout_agent",
        "query_workout": "workout_agent",
        "profile_management": "profile_agent",
        "progress_analysis": "progress_agent",
        "recommendation": "recommendation_agent",
        "general": "general_agent",
    }
    return mapping.get(intent, "general_agent")


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_graph() -> StateGraph:
    """Construct and compile the FitAI LangGraph StateGraph."""
    graph = StateGraph(FitAIState)

    # Nodes
    graph.add_node("router", classify_intent)
    graph.add_node("profile_agent", run_profile_agent)
    graph.add_node("nutrition_agent", run_nutrition_agent)
    graph.add_node("workout_agent", run_workout_agent)
    graph.add_node("progress_agent", run_progress_agent)
    graph.add_node("recommendation_agent", run_recommendation_agent)
    graph.add_node("general_agent", general_agent)

    # Entry point
    graph.set_entry_point("router")

    # Conditional routing after classification
    graph.add_conditional_edges(
        "router",
        route_by_intent,
        {
            "profile_agent": "profile_agent",
            "nutrition_agent": "nutrition_agent",
            "workout_agent": "workout_agent",
            "progress_agent": "progress_agent",
            "recommendation_agent": "recommendation_agent",
            "general_agent": "general_agent",
        },
    )

    # All domain nodes go straight to END
    for node in (
        "profile_agent",
        "nutrition_agent",
        "workout_agent",
        "progress_agent",
        "recommendation_agent",
        "general_agent",
    ):
        graph.add_edge(node, END)

    return graph.compile()


# Compiled graph singleton — imported by the chat API
fitai_graph = build_graph()
