from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Database — must use postgresql+psycopg2:// to target the psycopg2 driver
    DATABASE_URL: str = "postgresql+psycopg2://fitai_user:fitai_pass@localhost:5432/fitai"

    # Firebase
    FIREBASE_SERVICE_ACCOUNT_PATH: str = "./firebase-service-account.json"

    # LLM
    LLM_PROVIDER: str = "gemini"
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""

    # USDA
    USDA_API_KEY: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
