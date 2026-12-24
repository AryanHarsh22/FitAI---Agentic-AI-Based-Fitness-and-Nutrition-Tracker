"""Tests for Task 17 — error handling, security hardening, and input validation.

Covers:
- Global exception handler returns structured JSON on unhandled errors
- Security headers present on every response
- Request size limit (413)
- Chat message validation (empty, too long)
- Food search query validation (empty, too long)
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

# TestClient with raise_server_exceptions=False so we can test the 500 handler
client = TestClient(app, raise_server_exceptions=False)


# ── Auth helper (same pattern as other test files) ────────────────────────────

def _auth_headers() -> dict:
    return {"Authorization": "Bearer test-token"}


def _mock_auth(uid: str = "test-user"):
    """Context manager that overrides get_current_user."""
    from app.core.firebase import get_current_user
    from app.db.session import get_db

    app.dependency_overrides[get_current_user] = lambda: {"uid": uid}
    return uid


def _clear_overrides():
    app.dependency_overrides.clear()


# ── 1. Security headers ───────────────────────────────────────────────────────

class TestSecurityHeaders:
    def test_x_content_type_options_present(self):
        response = client.get("/health")
        assert response.headers.get("x-content-type-options") == "nosniff"

    def test_x_frame_options_present(self):
        response = client.get("/health")
        assert response.headers.get("x-frame-options") == "DENY"

    def test_referrer_policy_present(self):
        response = client.get("/health")
        assert "referrer-policy" in response.headers


# ── 2. Global exception handler ───────────────────────────────────────────────

class TestGlobalExceptionHandler:
    def test_unhandled_exception_returns_500_json(self):
        """An endpoint that raises an unexpected exception returns 500 with detail."""
        from fastapi import APIRouter
        boom_router = APIRouter()

        @boom_router.get("/test-boom-unique")
        def boom():
            raise RuntimeError("Unexpected boom")

        app.include_router(boom_router)
        response = client.get("/test-boom-unique")
        assert response.status_code == 500
        body = response.json()
        assert "detail" in body


# ── 3. Request size limit ─────────────────────────────────────────────────────

class TestRequestSizeLimit:
    def test_oversized_body_returns_413(self):
        """A request with Content-Length > 10 MB is rejected before hitting any handler."""
        oversized = "x" * (11 * 1024 * 1024)  # 11 MB
        response = client.post(
            "/api/chat",
            content=oversized,
            headers={
                "Authorization": "Bearer test",
                "content-type": "application/json",
                "content-length": str(len(oversized)),
            },
        )
        assert response.status_code == 413


# ── 4. Chat message validation ────────────────────────────────────────────────

class TestChatMessageValidation:
    def setup_method(self):
        _mock_auth()

    def teardown_method(self):
        _clear_overrides()

    def test_empty_message_returns_422(self):
        response = client.post(
            "/api/chat",
            json={"message": "   "},
            headers=_auth_headers(),
        )
        assert response.status_code == 422

    def test_message_too_long_returns_422(self):
        long_msg = "a" * 2001
        response = client.post(
            "/api/chat",
            json={"message": long_msg},
            headers=_auth_headers(),
        )
        assert response.status_code == 422

    def test_valid_message_passes_validation(self):
        """A valid message is accepted — we patch the graph to avoid a real LLM call."""
        from app.agents.graph import fitai_graph
        from app.agents.state import FitAIState

        async def mock_invoke(state: FitAIState, *args, **kwargs):
            state["final_response"] = "Mocked response"
            state["intent"] = "general"
            state["agent_outputs"] = {"general": {"response": "Mocked response"}}
            return state

        with patch.object(fitai_graph, "ainvoke", side_effect=mock_invoke):
            response = client.post(
                "/api/chat",
                json={"message": "Hello"},
                headers=_auth_headers(),
            )
        # 200 means validation passed (even if graph is mocked)
        assert response.status_code == 200

    def test_exactly_2000_chars_accepted(self):
        """Boundary: a 2000-character message should pass validation."""
        from app.agents.graph import fitai_graph
        from app.agents.state import FitAIState

        async def mock_invoke(state: FitAIState, *args, **kwargs):
            state["final_response"] = "ok"
            state["intent"] = "general"
            state["agent_outputs"] = {"general": {"response": "ok"}}
            return state

        boundary_msg = "a" * 2000
        with patch.object(fitai_graph, "ainvoke", side_effect=mock_invoke):
            response = client.post(
                "/api/chat",
                json={"message": boundary_msg},
                headers=_auth_headers(),
            )
        assert response.status_code == 200


# ── 5. Food search query validation ──────────────────────────────────────────

class TestFoodSearchValidation:
    def setup_method(self):
        _mock_auth()

    def teardown_method(self):
        _clear_overrides()

    def test_empty_query_returns_400(self):
        response = client.get(
            "/api/foods/search?q=   ",
            headers=_auth_headers(),
        )
        assert response.status_code == 400

    def test_query_too_long_returns_400(self):
        long_q = "a" * 201
        response = client.get(
            f"/api/foods/search?q={long_q}",
            headers=_auth_headers(),
        )
        assert response.status_code == 400

    def test_missing_query_param_returns_422(self):
        """The 'q' parameter is required; omitting it returns 422."""
        response = client.get(
            "/api/foods/search",
            headers=_auth_headers(),
        )
        assert response.status_code == 422
