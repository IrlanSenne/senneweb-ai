"""Central configuration — reads the .env. Switches Ollama (dev, free) <-> Claude (prod)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Which LLM to use: "ollama" (local, free) or "anthropic" (Claude API, paid)
    llm_provider: str = "ollama"

    # Ollama (development)
    ollama_model: str = "qwen3:4b-instruct"

    # Anthropic / Claude (production)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"


settings = Settings()
