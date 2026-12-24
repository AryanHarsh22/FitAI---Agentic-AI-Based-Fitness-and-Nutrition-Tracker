from __future__ import annotations
from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict


class FitAIState(TypedDict):
    user_id: str                          # Firebase UID of the authenticated user
    user_message: str                     # Current user input
    intent: Optional[str]                 # Classified intent (set by router)
    agent_outputs: Dict[str, Any]         # Keyed outputs from each agent
    final_response: Optional[str]         # Final natural language response to user
    conversation_history: List[Dict[str, str]]  # Last N messages [{role, content}]
    active_date: Optional[str]            # Date context (ISO format) if relevant
    needs_confirmation: bool              # True if agent needs user to confirm ambiguous data
    confirmation_data: Optional[Dict[str, Any]]  # Data awaiting confirmation
