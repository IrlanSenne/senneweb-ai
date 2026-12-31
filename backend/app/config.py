"""Central configuration — reads the .env. Switches Ollama (dev, free) <-> Claude (prod)."""
import os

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

    # WordPress (publishing via REST API + Application Password)
    wp_base_url: str = ""       # e.g. https://senneweb.online
    wp_user: str = ""           # WP username
    wp_app_password: str = ""   # WP application password (regenerate; keep in .env)

    # Hostinger (domain search/purchase + hosting provisioning — see agent/hostinger.py)
    hostinger_token_api: str = ""
    # Hostinger has no sandbox: every API call, including a purchase, hits the
    # real account. True (default) logs what a purchase WOULD do instead of
    # calling the paid endpoint — flip to False only once this is trusted.
    hostinger_dry_run: bool = True

    # Render (registers each client's purchased domain as a Custom Domain of
    # THIS backend service, so Render provisions its TLS cert automatically —
    # see agent/render_api.py, called from main.py's Stripe webhook).
    render_api_key: str = ""     # dashboard -> Account Settings -> API Keys
    render_service_id: str = ""  # this backend service's id, e.g. "srv-xxxxx" (in its dashboard URL)

    # Stripe (one-time site-build checkout; see agent/payments.py). Both the
    # LIVE keys and a TEST ("_dev") pair can sit in .env/Render at the same
    # time — stripe_test_mode picks which pair is actually used, so going
    # back to testing never means re-typing keys. Default False: whichever
    # environment doesn't set STRIPE_TEST_MODE stays on the live keys.
    stripe_secret_key: str = ""           # sk_live_...
    stripe_webhook_secret: str = ""       # whsec_... (live endpoint)
    stripe_secret_key_dev: str = ""       # sk_test_...
    stripe_webhook_secret_dev: str = ""   # whsec_..._test (test endpoint)
    stripe_test_mode: bool = False

    @property
    def active_stripe_secret_key(self) -> str:
        return self.stripe_secret_key_dev if self.stripe_test_mode else self.stripe_secret_key

    @property
    def active_stripe_webhook_secret(self) -> str:
        return self.stripe_webhook_secret_dev if self.stripe_test_mode else self.stripe_webhook_secret

    # Conversation checkpoint storage. Empty = in-memory (lost on every restart,
    # fine for local dev); set to a Postgres URL in production so an interview
    # survives a Render free-tier idle spin-down.
    database_url: str = ""

    # LangSmith (optional tracing/cost observability for the LangGraph agent).
    # This workspace lives on the AWS-hosted region, not LangSmith's default
    # endpoint — without LANGSMITH_ENDPOINT every API call 403s.
    langsmith_api_key: str = ""
    langsmith_endpoint: str = "https://aws.api.smith.langchain.com"
    langsmith_project: str = "senneweb-ai-production"


settings = Settings()

# Render sets RENDER_EXTERNAL_URL automatically for a web service; local dev
# has neither, so it falls back to the FastAPI dev server's own address.
# Used for absolute URLs (uploaded logo/photos, and the preview's inline
# editor's own save-call) that must work from a different origin than this
# backend (the client's browser, or WordPress's proxy).
BACKEND_PUBLIC_URL = (
    os.environ.get("BACKEND_PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "http://localhost:8000"
).rstrip("/")

# langchain-core reads these straight from the process environment, not from
# this Settings object, so they must be copied over before any LLM/graph is built.
if settings.langsmith_api_key:
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
