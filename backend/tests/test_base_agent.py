"""Tests for backend/app/agents/base.py — retry utilities and BaseAgent."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from app.agents.base import BaseAgent, with_retry, with_retry_async
from app.agents.state import FitAIState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(**overrides) -> FitAIState:
    base: FitAIState = {
        "user_id": "test-uid",
        "user_message": "hello",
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


# ---------------------------------------------------------------------------
# with_retry (synchronous)
# ---------------------------------------------------------------------------

class TestWithRetry:
    def test_succeeds_on_first_try(self):
        """Function called exactly once and returns its value."""
        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            return "ok"

        wrapped = with_retry(fn, max_attempts=3, base_delay=0)
        result = wrapped()

        assert result == "ok"
        assert call_count == 1

    def test_retries_on_failure(self):
        """Function fails twice then succeeds on the third call."""
        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError(f"attempt {call_count} failed")
            return "recovered"

        # Patch time.sleep so the test doesn't actually wait
        with patch("app.agents.base.time.sleep"):
            wrapped = with_retry(fn, max_attempts=3, base_delay=1.0)
            result = wrapped()

        assert result == "recovered"
        assert call_count == 3

    def test_raises_after_max_attempts(self):
        """Always-failing function raises after max_attempts exhausted."""
        call_count = 0

        def fn():
            nonlocal call_count
            call_count += 1
            raise RuntimeError("always fails")

        with patch("app.agents.base.time.sleep"):
            wrapped = with_retry(fn, max_attempts=3, base_delay=1.0)
            with pytest.raises(RuntimeError, match="always fails"):
                wrapped()

        assert call_count == 3

    def test_exponential_backoff_delays(self):
        """Sleep is called with exponentially increasing delays."""
        def fn():
            raise ValueError("fail")

        sleep_calls = []
        with patch("app.agents.base.time.sleep", side_effect=lambda d: sleep_calls.append(d)):
            wrapped = with_retry(fn, max_attempts=3, base_delay=1.0)
            with pytest.raises(ValueError):
                wrapped()

        # attempt 0: no sleep; attempt 1: 1*(2^1)=2s; attempt 2: 1*(2^2)=4s
        assert sleep_calls == [2.0, 4.0]


# ---------------------------------------------------------------------------
# with_retry_async
# ---------------------------------------------------------------------------

class TestWithRetryAsync:
    @pytest.mark.asyncio
    async def test_succeeds_on_first_try(self):
        """Async function called once and returns its value."""
        call_count = 0

        async def fn(state):
            nonlocal call_count
            call_count += 1
            return "async-ok"

        result = await with_retry_async(fn, 3, 0, _make_state())
        assert result == "async-ok"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure(self):
        """Async function fails twice then succeeds."""
        call_count = 0

        async def fn(state):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("async fail")
            return "async-recovered"

        with patch("app.agents.base.asyncio.sleep", new_callable=AsyncMock):
            result = await with_retry_async(fn, 3, 1.0, _make_state())

        assert result == "async-recovered"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_after_max_attempts(self):
        """Always-failing async function raises after max_attempts."""
        call_count = 0

        async def fn(state):
            nonlocal call_count
            call_count += 1
            raise RuntimeError("async always fails")

        with patch("app.agents.base.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(RuntimeError, match="async always fails"):
                await with_retry_async(fn, 3, 1.0, _make_state())

        assert call_count == 3


# ---------------------------------------------------------------------------
# BaseAgent.invoke — exception handling
# ---------------------------------------------------------------------------

class TestBaseAgentInvoke:
    @pytest.mark.asyncio
    async def test_invoke_handles_exception(self):
        """When _run always raises, invoke catches it and sets final_response."""

        class BrokenAgent(BaseAgent):
            name = "broken"

            async def _run(self, state: FitAIState) -> FitAIState:
                raise RuntimeError("simulated failure")

        agent = BrokenAgent()
        state = _make_state()

        with patch("app.agents.base.asyncio.sleep", new_callable=AsyncMock):
            result = await agent.invoke(state)

        assert result["final_response"] is not None
        assert "error" in result["final_response"].lower()

    @pytest.mark.asyncio
    async def test_invoke_returns_state_on_success(self):
        """When _run succeeds, invoke returns whatever _run returned."""

        class GoodAgent(BaseAgent):
            name = "good"

            async def _run(self, state: FitAIState) -> FitAIState:
                state["final_response"] = "all good"
                return state

        agent = GoodAgent()
        state = _make_state()

        result = await agent.invoke(state)

        assert result["final_response"] == "all good"

    @pytest.mark.asyncio
    async def test_base_agent_run_raises_not_implemented(self):
        """Calling _run on BaseAgent directly raises NotImplementedError."""
        agent = BaseAgent()
        state = _make_state()

        with pytest.raises(NotImplementedError):
            await agent._run(state)
