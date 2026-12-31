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
import functools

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


@functools.lru_cache(maxsize=16)
def domain_annual_price_cents(tld: str) -> int | None:
    """First-year catalog price (cents, EUR) for `tld` (no leading dot, e.g.
    "pt", "com", "com.br") — shown to the client as a symbolic estimate
    while no real domain purchase happens yet. None if not found."""
    items = get_catalog(category="DOMAIN", name=f".{tld.upper()}*")
    target = f".{tld.upper()} DOMAIN"
    for item in items:
        if item.get("name", "").strip().upper() != target:
            continue
        for price in item.get("prices", []):
            if price.get("period") == 1 and price.get("period_unit") == "year":
                return price.get("first_period_price")
    return None


def domain_item_id(tld: str) -> str | None:
    """Catalog item id for `tld`'s 1-year registration (no leading dot) —
    the `item_id` purchase_domain() needs. None if not found."""
    items = get_catalog(category="DOMAIN", name=f".{tld.upper()}*")
    target = f".{tld.upper()} DOMAIN"
    for item in items:
        if item.get("name", "").strip().upper() != target:
            continue
        for price in item.get("prices", []):
            if price.get("period") == 1 and price.get("period_unit") == "year":
                return price.get("id")
    return None


def domain_annual_price_text(domain: str) -> str | None:
    """"X,XX€/ano (estimado, IVA incluído)" for `domain` ("name.tld"), or None
    if the catalog has no matching price — purely informational display, used
    in chat, the confirmation popup and the checkout description; no
    purchase happens from this (see purchase_domain, still DRY_RUN-gated)."""
    tld = domain.split(".", 1)[1] if "." in domain else ""
    try:
        cents = domain_annual_price_cents(tld)
    except Exception:  # noqa: BLE001 — price is a nice-to-have, never blocks anything
        return None
    if cents is None:
        return None
    return f"{cents / 100:.2f}".replace(".", ",") + "€/ano (estimado, IVA incluído)"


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


def point_domain_to_backend(domain: str, backend_host: str) -> dict:
    """Point a just-bought domain at our own backend (the Host-header site
    main.py serves — see serve_client_domain), so no separate hosting
    account is needed: CNAME www -> backend_host, ALIAS @ -> backend_host
    (ALIAS/ANAME flattens to an A lookup at the zone apex, where a plain
    CNAME isn't legal). Only ever called for a domain we actually just
    purchased for real (never in HOSTINGER_DRY_RUN — there's no real zone
    to edit then). Uses the add-one-record endpoint (not the deprecated
    bulk PUT) so it can't clobber unrelated records like MX/TXT mail setup.
    """
    results = {}
    for name, rtype in (("www", "CNAME"), ("@", "ALIAS")):
        r = requests.post(
            f"{BASE_URL}/api/dns/v1/zones/{domain}/records",
            headers=_headers(),
            json={"name": name, "type": rtype, "content": backend_host, "ttl": 3600},
            timeout=30,
        )
        r.raise_for_status()
        results[f"{name}/{rtype}"] = r.json() if r.content else {"ok": True}
    return results
