from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

GEMINI_MODEL = "gemini-3.1-flash-lite"


class Settings(BaseSettings):
    """Read from environment / .env. Never hardcode keys."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_key: str = ""
    sis_api_base_url: str = "http://localhost:5080"
    gemini_api_key: SecretStr = SecretStr("")
    # Set only after checking the key's project is Free and this model has usable quota.
    gemini_free_tier_confirmed: bool = False
    llm_max_tokens: int = 2048
    # The model may call tools a few times before it answers; stop after this many rounds.
    llm_max_tool_rounds: int = 6
    # KnowledgeChunks only (write on /ingest, read when searching).
    sql_connection_string: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
