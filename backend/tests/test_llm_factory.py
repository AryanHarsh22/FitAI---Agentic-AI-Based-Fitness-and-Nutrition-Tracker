"""Unit tests for the LLM factory (app.core.llm.get_llm)."""
from unittest.mock import patch, MagicMock
import pytest

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic


def _mock_settings(provider: str):
    """Return a mock Settings object with the given provider."""
    s = MagicMock()
    s.LLM_PROVIDER = provider
    s.GEMINI_API_KEY = "fake-gemini-key"
    s.OPENAI_API_KEY = "fake-openai-key"
    s.ANTHROPIC_API_KEY = "fake-anthropic-key"
    return s


def test_get_llm_gemini():
    with patch("app.core.llm.get_settings", return_value=_mock_settings("gemini")):
        from app.core.llm import get_llm
        llm = get_llm()
    assert isinstance(llm, ChatGoogleGenerativeAI)


def test_get_llm_openai():
    with patch("app.core.llm.get_settings", return_value=_mock_settings("openai")):
        from app.core.llm import get_llm
        llm = get_llm()
    assert isinstance(llm, ChatOpenAI)


def test_get_llm_anthropic():
    with patch("app.core.llm.get_settings", return_value=_mock_settings("anthropic")):
        from app.core.llm import get_llm
        llm = get_llm()
    assert isinstance(llm, ChatAnthropic)


def test_get_llm_unknown_provider_raises():
    with patch("app.core.llm.get_settings", return_value=_mock_settings("unknown")):
        from app.core.llm import get_llm
        with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
            get_llm()
