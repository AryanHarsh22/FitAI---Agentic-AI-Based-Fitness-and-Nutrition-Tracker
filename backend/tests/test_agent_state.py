"""Tests for FitAIState TypedDict definition."""
from app.agents.state import FitAIState


def make_state(**overrides) -> FitAIState:
    """Return a fully-populated FitAIState with sensible defaults."""
    base: FitAIState = {
        "user_id": "uid_abc123",
        "user_message": "I had oats for breakfast",
        "intent": None,
        "agent_outputs": {},
        "final_response": None,
        "conversation_history": [],
        "active_date": None,
        "needs_confirmation": False,
        "confirmation_data": None,
    }
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def test_fitaistate_instantiation():
    """FitAIState can be created as a dict with all required fields."""
    state = make_state()
    assert state["user_id"] == "uid_abc123"
    assert state["user_message"] == "I had oats for breakfast"
    assert state["needs_confirmation"] is False
    assert state["conversation_history"] == []
    assert state["agent_outputs"] == {}


def test_optional_fields_accept_none():
    """Optional fields (intent, final_response, active_date, confirmation_data) can be None."""
    state = make_state()
    assert state["intent"] is None
    assert state["final_response"] is None
    assert state["active_date"] is None
    assert state["confirmation_data"] is None


def test_optional_fields_accept_values():
    """Optional fields accept non-None values."""
    state = make_state(
        intent="log_nutrition",
        final_response="Logged your breakfast.",
        active_date="2025-07-14",
        confirmation_data={"food": "oats", "grams": 100},
    )
    assert state["intent"] == "log_nutrition"
    assert state["final_response"] == "Logged your breakfast."
    assert state["active_date"] == "2025-07-14"
    assert state["confirmation_data"]["food"] == "oats"


def test_agent_outputs_accepts_nested_dicts():
    """agent_outputs accepts nested dict values from multiple agents."""
    nested = {
        "nutrition_agent": {"calories": 350, "protein": 12.5},
        "workout_agent": {"sets": 3, "reps": 10, "exercise": "bench press"},
    }
    state = make_state(agent_outputs=nested)
    assert state["agent_outputs"]["nutrition_agent"]["calories"] == 350
    assert state["agent_outputs"]["workout_agent"]["exercise"] == "bench press"


def test_conversation_history_structure():
    """conversation_history holds a list of role/content dicts."""
    history = [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello! How can I help?"},
    ]
    state = make_state(conversation_history=history)
    assert len(state["conversation_history"]) == 2
    assert state["conversation_history"][0]["role"] == "user"
    assert state["conversation_history"][1]["role"] == "assistant"
