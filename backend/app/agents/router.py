"""Conversational router — classifies user intent and routes to the right agent.

The router is itself a LangGraph node (a simple async function, not a full
BaseAgent subclass) because it does not use tools — it only calls the LLM once
to classify intent and writes the result into ``state["intent"]``.

Supported intents
-----------------
- ``log_food``          — user is logging a meal or food item
- ``query_nutrition``   — user is asking about their nutrition data
- ``log_workout``       — user is logging a workout session
- ``query_workout``     — user is asking about their workout history/progress
- ``profile_management``— user is asking about or updating their profile / weight
- ``progress_analysis`` — user wants a weekly progress summary
- ``recommendation``    — user wants AI recommendations
- ``general``           — anything else (handled conversationally)
"""
from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.base import extract_text
from app.agents.state import FitAIState
from app.core.llm import get_llm

logger = logging.getLogger(__name__)

_VALID_INTENTS = {
    "log_food",
    "query_nutrition",
    "log_workout",
    "query_workout",
    "profile_management",
    "progress_analysis",
    "recommendation",
    "general",
}

_ROUTER_SYSTEM = """You are an intent classifier for a fitness assistant chatbot.

Given the user's message, output EXACTLY one of these intent labels and nothing else:

log_food           — logging a meal, food item, or calorie intake
query_nutrition    — asking about calories, macros, or daily/weekly nutrition totals
log_workout        — logging a workout, exercise, sets, reps, or weight lifted
query_workout      — asking about workout history, volume, PRs, or exercise progress
profile_management — viewing or updating fitness profile, weight, goals, or measurements
progress_analysis  — asking for a weekly progress summary or how they are doing overall
recommendation     — asking for fitness or nutrition advice or personalised recommendations
general            — anything else (greetings, general questions, off-topic)

Output only the label. No punctuation, no explanation.
"""


async def classify_intent(state: FitAIState) -> FitAIState:
    """LangGraph node: classify the user's intent and store it in state."""
    try:
        llm = get_llm(temperature=0.0)
        messages = [
            SystemMessage(content=_ROUTER_SYSTEM),
            HumanMessage(content=state["user_message"]),
        ]
        response = await llm.ainvoke(messages)
        raw = extract_text(response).strip().lower().split()[0] if extract_text(response).strip() else "general"
        # Strip any trailing punctuation
        raw = raw.rstrip(".,;:")
        intent = raw if raw in _VALID_INTENTS else "general"
        state["intent"] = intent
        logger.debug("Router classified '%s' → %s", state["user_message"][:60], intent)
    except Exception as exc:  # noqa: BLE001
        logger.error("Router classification failed: %s — defaulting to 'general'", exc)
        state["intent"] = "general"
    return state
