"""Base agent utilities shared across all FitAI LangGraph agents."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, List, Optional, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool

from app.agents.state import FitAIState
from app.core.llm import get_llm

logger = logging.getLogger(__name__)

T = TypeVar("T")


def extract_text(response) -> str:
    """Extract plain text from an LLM response.

    Gemini 3.x returns ``response.content`` as a list of content-part dicts
    (``[{"type": "text", "text": "..."}]``), while OpenAI and older Gemini
    versions return a plain string.  This helper handles both.
    """
    content = getattr(response, "content", None)
    if content is None:
        return str(response)
    if isinstance(content, str):
        return content
    # List of content parts — join all text parts
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(part.get("text", ""))
            elif isinstance(part, str):
                parts.append(part)
            else:
                parts.append(str(part))
        return "".join(parts)
    return str(content)


def with_retry(
    func: Callable[..., T],
    max_attempts: int = 3,
    base_delay: float = 1.0,
) -> Callable[..., T]:
    """Wrap a callable with exponential-backoff retry (synchronous version).

    Returns a wrapper that, when called with (*args, **kwargs), will invoke
    *func* up to *max_attempts* times.  Between attempts the wrapper sleeps
    for ``base_delay * (2 ** attempt)`` seconds (attempt is 0-indexed, so the
    first retry waits ``base_delay * 2``, the second waits ``base_delay * 4``,
    etc.).  The original exception is re-raised after the final attempt.
    """

    def wrapper(*args: Any, **kwargs: Any) -> T:
        last_exc: Exception | None = None
        for attempt in range(max_attempts):
            if attempt > 0:
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "Retry %d/%d for %s after error: %s — waiting %.1fs",
                    attempt,
                    max_attempts - 1,
                    getattr(func, "__name__", repr(func)),
                    last_exc,
                    delay,
                )
                time.sleep(delay)
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                last_exc = exc
        raise last_exc  # type: ignore[misc]

    return wrapper


async def with_retry_async(
    func: Callable[..., Any],
    max_attempts: int = 3,
    base_delay: float = 1.0,
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Async version of retry with exponential backoff.

    Calls ``await func(*args, **kwargs)`` up to *max_attempts* times.
    Between attempts it sleeps for ``base_delay * (2 ** attempt)`` seconds
    (same schedule as the synchronous version).  Re-raises on final failure.
    """
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        if attempt > 0:
            delay = base_delay * (2 ** attempt)
            logger.warning(
                "Async retry %d/%d for %s after error: %s — waiting %.1fs",
                attempt,
                max_attempts - 1,
                getattr(func, "__name__", repr(func)),
                last_exc,
                delay,
            )
            await asyncio.sleep(delay)
        try:
            return await func(*args, **kwargs)
        except Exception as exc:
            last_exc = exc
    raise last_exc  # type: ignore[misc]


class BaseAgent:
    """Shared base for all FitAI agents."""

    name: str = "base"
    system_prompt: str = "You are a helpful AI assistant."

    def __init__(
        self,
        tools: Optional[List[BaseTool]] = None,
        temperature: float = 0.1,
    ):
        self.tools = tools or []
        self.temperature = temperature
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_llm(temperature=self.temperature)
            if self.tools:
                self._llm = self._llm.bind_tools(self.tools)
        return self._llm

    def get_system_message(self, state: FitAIState) -> SystemMessage:
        """Build system message, optionally injecting state context."""
        return SystemMessage(content=self.system_prompt)

    async def invoke(self, state: FitAIState) -> FitAIState:
        """Main entry point called by the LangGraph node.

        Subclasses should override ``_run()`` not ``invoke()``.
        """
        try:
            return await with_retry_async(self._run, 3, 1.0, state)
        except Exception as e:
            logger.error("Agent %s failed after retries: %s", self.name, e)
            state["final_response"] = (
                "I encountered an error processing your request. Please try again."
            )
            return state

    async def _run(self, state: FitAIState) -> FitAIState:
        """Override in subclasses to implement agent logic."""
        raise NotImplementedError
