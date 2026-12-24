"""LLM factory — returns a provider-specific LangChain chat model instance."""
from app.core.config import get_settings


def get_llm(**kwargs):
    """Return a fresh LangChain chat model instance for the configured provider.

    Extra keyword arguments (e.g. temperature=0) are forwarded to the model
    constructor so callers can tune behaviour without needing their own imports.

    Raises:
        ValueError: when LLM_PROVIDER is set to an unrecognised value.
    """
    settings = get_settings()
    provider = (settings.LLM_PROVIDER or "gemini").lower()

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model="gemini-3.5-flash-lite",
            google_api_key=settings.GEMINI_API_KEY,
            **kwargs,
        )

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model="gpt-4o-mini",
            api_key=settings.OPENAI_API_KEY,
            **kwargs,
        )

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model="claude-3-haiku-20240307",
            api_key=settings.ANTHROPIC_API_KEY,
            **kwargs,
        )

    raise ValueError(
        f"Unknown LLM_PROVIDER '{provider}'. "
        "Supported values are: 'gemini', 'openai', 'anthropic'."
    )
