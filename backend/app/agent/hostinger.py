"""Hostinger API client: domain availability/catalog (free to call) and domain
purchase (real money — see DRY_RUN below).

Hostinger has no sandbox: every call, including a purchase, hits the real
account (confirmed against their OpenAPI spec, developers.hostinger.com).
Auth and the dry-run switch come from .env (see app/config.py); NEVER
hardcode the token here.

Endpoints used (OpenAPI v11.2.0):
  GET  /api/billing/v1/catalog                 — priced items, filter by category/name
  POST /api/domains/v1/availability             — check if a domain is free, multi-TLD
  POST /api/domains/v1/availability/alternatives-from-description
  POST /api/domains/v1/portfolio                — buy a domain (REAL MONEY unless DRY_RUN)

Roadmap after this: a graph node that suggests a domain from the business
name, checks availability, and lets the client confirm — still no purchase.
Purchase only gets wired in once the payment gateway is chosen.
"""
import requests

from app.config import settings

BASE_URL = "https://developers.hostinger.com"


def _headers() -> dict:
    if not settings.hostinger_token_api:
        raise RuntimeError("Hostinger não configurado: falta HOSTINGER_TOKEN_API no .env.")
    return {"Authorization": f"Bearer {settings.hostinger_token_api}"}


def get_catalog(category: str | None = None, name: str | None = None) -> list[dict]:
    """List priced catalog items. `category="DOMAIN"` + `name=".COM*"` for .com pricing."""
    params = {k: v for k, v in {"category": category, "name": name}.items() if v}
    r = requests.get(f"{BASE_URL}/api/billing/v1/catalog", headers=_headers(), params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def check_availability(domain: str, tlds: list[str], with_alternatives: bool = False) -> dict:
    """Check if `domain` (no TLD, e.g. "treino-pro") is free across `tlds` (no leading dot)."""
    payload = {"domain": domain, "tlds": tlds, "with_alternatives": with_alternatives}
    r = requests.post(f"{BASE_URL}/api/domains/v1/availability", headers=_headers(), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def suggest_from_description(description: str, limit: int = 5) -> dict:
    """Suggest domain names from a free-text business description (e.g. the brief's
    business_type + name) — handy when the client's own name is already taken."""
    payload = {"description": description, "limit": limit}
    r = requests.post(
        f"{BASE_URL}/api/domains/v1/availability/alternatives-from-description",
        headers=_headers(), json=payload, timeout=30,
    )
    r.raise_for_status()
    return r.json()


def purchase_domain(domain: str, item_id: str, domain_contacts: dict | None = None) -> dict:
    """Buy `domain` using catalog `item_id` (from get_catalog). REAL MONEY on our
    Hostinger account unless HOSTINGER_DRY_RUN=true (the default — see .env).

    `domain_contacts` (optional): {"owner_id": int, "admin_id": int,
    "billing_id": int, "tech_id": int} — contact IDs already on file in the
    Hostinger account; omit to use the account's own default contact.
    """
    payload = {"domain": domain, "item_id": item_id}
    if domain_contacts:
        payload["domain_contacts"] = domain_contacts

    if settings.hostinger_dry_run:
        return {"dry_run": True, "would_purchase": payload}

    r = requests.post(f"{BASE_URL}/api/domains/v1/portfolio", headers=_headers(), json=payload, timeout=60)
    r.raise_for_status()
    return r.json()
