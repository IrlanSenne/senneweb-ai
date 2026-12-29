"""Returns the LLM based on config. The SAME interface serves Ollama and Claude,
so the rest of the code does not change when moving from dev (Ollama) to prod (Claude)."""
from app.config import settings


def get_llm():
    if settings.llm_provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        # No custom temperature here: current Claude models reject a
        # non-default temperature (raises ValueError), so we just use the
        # model's default.
        return ChatAnthropic(
            model=settings.anthropic_model,
            api_key=settings.anthropic_api_key,
        )

    # default: ollama (local, free) — to develop without spending
    from langchain_ollama import ChatOllama

    return ChatOllama(model=settings.ollama_model, temperature=0.7)
