"""Chat API — POST /api/chat wired to the LangGraph multi-agent graph.

Conversation history is persisted to the ``conversation_history`` table so
subsequent turns can include recent context.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.agents.graph import fitai_graph
from app.agents.state import FitAIState
from app.core.firebase import get_current_user
from app.db.session import get_db
from app.models.metrics import ConversationHistory, ConversationRole

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

_HISTORY_WINDOW = 10  # number of past turns to load into agent context


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    active_date: str | None = None  # ISO date override (YYYY-MM-DD)

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("message must not be empty")
        if len(v) > 2000:
            raise ValueError("message must not exceed 2000 characters")
        return v


class ChatResponse(BaseModel):
    response: str
    agent_used: str = "general"
    intent: str | None = None
    needs_confirmation: bool = False
    confirmation_data: dict | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_history(db: Session, user_id: str) -> list[dict]:
    """Return the last ``_HISTORY_WINDOW`` turns as [{role, content}] dicts."""
    rows = (
        db.query(ConversationHistory)
        .filter(ConversationHistory.user_id == user_id)
        .order_by(ConversationHistory.created_at.desc())
        .limit(_HISTORY_WINDOW)
        .all()
    )
    # Reverse so oldest is first (chronological order for the LLM)
    return [
        {"role": row.role.value, "content": row.message}
        for row in reversed(rows)
    ]


def _save_turn(
    db: Session,
    user_id: str,
    user_message: str,
    assistant_reply: str,
    agent_used: str,
) -> None:
    """Persist the user message and assistant reply to conversation_history."""
    db.add(
        ConversationHistory(
            user_id=user_id,
            role=ConversationRole.user,
            message=user_message,
            agent_used=agent_used,
        )
    )
    db.add(
        ConversationHistory(
            user_id=user_id,
            role=ConversationRole.assistant,
            message=assistant_reply,
            agent_used=agent_used,
        )
    )
    db.commit()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("", response_model=ChatResponse, status_code=200)
async def chat(
    body: ChatRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Route the user's message through the LangGraph agent graph."""
    user_id: str = current_user["uid"]
    conversation_history = _load_history(db, user_id)

    state: FitAIState = {
        "user_id": user_id,
        "user_message": body.message,
        "intent": None,
        "agent_outputs": {},
        "final_response": None,
        "conversation_history": conversation_history,
        "active_date": body.active_date or datetime.now(timezone.utc).date().isoformat(),
        "needs_confirmation": False,
        "confirmation_data": None,
    }

    try:
        result: FitAIState = await fitai_graph.ainvoke(state)
    except Exception as exc:
        logger.error("Graph invocation failed for user %s: %s", user_id, exc)
        result = state
        result["final_response"] = (
            "I ran into an issue processing your request. Please try again."
        )
        result["intent"] = "general"

    response_text = result.get("final_response") or "I'm not sure how to respond to that."
    intent = result.get("intent") or "general"

    # Determine which agent handled the request
    agent_used = "general"
    for key in ("nutrition", "workout", "profile", "progress", "recommendation", "general"):
        if key in result.get("agent_outputs", {}):
            agent_used = key
            break

    # Persist conversation turn (best-effort — don't fail the response on DB error)
    try:
        _save_turn(db, user_id, body.message, response_text, agent_used)
    except Exception as exc:
        logger.warning("Failed to persist conversation history: %s", exc)

    return ChatResponse(
        response=response_text,
        agent_used=agent_used,
        intent=intent,
        needs_confirmation=result.get("needs_confirmation", False),
        confirmation_data=result.get("confirmation_data"),
    )


@router.get("/history", response_model=list[dict])
async def get_chat_history(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return the last 20 conversation turns for the authenticated user."""
    user_id: str = current_user["uid"]
    rows = (
        db.query(ConversationHistory)
        .filter(ConversationHistory.user_id == user_id)
        .order_by(ConversationHistory.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": str(row.id),
            "role": row.role.value,
            "message": row.message,
            "agent_used": row.agent_used,
            "created_at": row.created_at.isoformat(),
        }
        for row in reversed(rows)
    ]
